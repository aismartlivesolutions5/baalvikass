# face_detection.py  (V2.1)
# MediaPipe for face/pose/gaze + OPTIONAL DeepFace for emotions
# - Iris gaze requires refine_landmarks=True
# - Head pose uses SolvePnP for yaw/pitch/roll (degrees)
# - Hearing score tuned for short (8s) clips (yaw + gaze + mouth + prior blend)
# - DeepFace emotions: uses MediaPipe face bbox crop + detector_backend="skip" (fast, consistent)

import math
import cv2
import mediapipe as mp
import numpy as np
from typing import Dict, List, Tuple, Optional
from loguru import logger

from config import Config


class VideoAnalyzer:
    # --------------------------
    # FaceMesh landmark indices
    # --------------------------
    LIP_CORNER_LEFT = 61
    LIP_CORNER_RIGHT = 291
    LIP_UPPER_MID = 0
    LIP_LOWER_MID = 17

    EYEBROW_LEFT_OUTER = 70
    EYEBROW_LEFT_INNER = 66
    EYEBROW_RIGHT_INNER = 296
    EYEBROW_RIGHT_OUTER = 300

    EYE_LEFT_TOP = 27
    EYE_RIGHT_TOP = 257

    EYE_LEFT_OUTER_CORNER = 33
    EYE_LEFT_INNER_CORNER = 133
    EYE_RIGHT_OUTER_CORNER = 263
    EYE_RIGHT_INNER_CORNER = 362

    EYE_LEFT_UPPER_LID = 159
    EYE_LEFT_LOWER_LID = 145
    EYE_RIGHT_UPPER_LID = 386
    EYE_RIGHT_LOWER_LID = 374

    RIGHT_IRIS = [469, 470, 471, 472]
    LEFT_IRIS = [474, 475, 476, 477]

    FACE_WIDTH_LEFT = 234
    FACE_WIDTH_RIGHT = 454

    # SolvePnP landmark set
    NOSE_TIP = 1
    CHIN = 152
    LEFT_EYE_OUTER = 33
    RIGHT_EYE_OUTER = 263
    LEFT_MOUTH = 61
    RIGHT_MOUTH = 291

    def __init__(self, video_path: str):
        self.video_path = video_path

        self.mp_face_detection = mp.solutions.face_detection
        self.mp_face_mesh = mp.solutions.face_mesh

        self.face_detection = self.mp_face_detection.FaceDetection(
            min_detection_confidence=getattr(Config, "MEDIAPIPE_MIN_DETECTION_CONFIDENCE", 0.5)
        )

        self.face_mesh = self.mp_face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=True,  # iris landmarks
            min_detection_confidence=getattr(Config, "MEDIAPIPE_MIN_DETECTION_CONFIDENCE", 0.5),
            min_tracking_confidence=getattr(Config, "MEDIAPIPE_MIN_TRACKING_CONFIDENCE", 0.5),
        )

        self.video_capture = None
        self.fps = None
        self.total_frames = 0

        # Optional DeepFace
        self.deepface_enabled = bool(getattr(Config, "USE_DEEPFACE", True))
        self._deepface = None
        self._emo_ema = {
            "smile_score": 0.0,
            "sadness_score": 0.0,
            "fear_score": 0.0,
            "nervousness_score": 0.0
        }
        self._deepface_stride = None
        self._debug_logged = False

        # Cache latest face bbox per frame (pixels): (x0,y0,x1,y1) or None
        self._last_face_bbox_px = None

    # -------------------------------------------------------------------------
    # Video lifecycle
    # -------------------------------------------------------------------------
    def open_video(self) -> bool:
        try:
            self.video_capture = cv2.VideoCapture(self.video_path)
            if not self.video_capture.isOpened():
                logger.error(f"Failed to open video: {self.video_path}")
                return False

            self.fps = float(self.video_capture.get(cv2.CAP_PROP_FPS) or 0.0)
            self.total_frames = int(self.video_capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if self.fps <= 0:
                self.fps = 30.0

            logger.info(f"Video opened: {self.total_frames} frames at {self.fps:.2f} FPS")

            target_emo_fps = float(getattr(Config, "DEEPFACE_SAMPLE_FPS", 2.0))
            self._deepface_stride = max(1, int(round(self.fps / max(0.1, target_emo_fps))))
            return True
        except Exception as e:
            logger.error(f"Failed to open video: {e}")
            return False

    def close_video(self):
        try:
            if self.video_capture:
                self.video_capture.release()
        finally:
            # IMPORTANT for long-running servers: close MediaPipe graphs
            try:
                self.face_mesh.close()
            except Exception:
                pass
            try:
                self.face_detection.close()
            except Exception:
                pass

    # -------------------------------------------------------------------------
    # Helpers: bbox crop
    # -------------------------------------------------------------------------
    @staticmethod
    def _clip_bbox(x0, y0, x1, y1, w, h):
        x0 = int(max(0, min(w - 1, x0)))
        y0 = int(max(0, min(h - 1, y0)))
        x1 = int(max(0, min(w - 1, x1)))
        y1 = int(max(0, min(h - 1, y1)))
        if x1 <= x0 or y1 <= y0:
            return None
        return (x0, y0, x1, y1)

    def _bbox_from_detection(self, det, frame_w: int, frame_h: int) -> Optional[Tuple[int, int, int, int]]:
        try:
            rb = det.location_data.relative_bounding_box
            x0 = rb.xmin * frame_w
            y0 = rb.ymin * frame_h
            x1 = (rb.xmin + rb.width) * frame_w
            y1 = (rb.ymin + rb.height) * frame_h

            margin = float(getattr(Config, "DEEPFACE_CROP_MARGIN", 0.20))
            dx = (x1 - x0) * margin
            dy = (y1 - y0) * margin

            return self._clip_bbox(x0 - dx, y0 - dy, x1 + dx, y1 + dy, frame_w, frame_h)
        except Exception:
            return None

    def _bbox_from_landmarks(self, face_landmarks, frame_w: int, frame_h: int) -> Optional[Tuple[int, int, int, int]]:
        try:
            xs = [lm.x for lm in face_landmarks.landmark]
            ys = [lm.y for lm in face_landmarks.landmark]
            x0, x1 = min(xs) * frame_w, max(xs) * frame_w
            y0, y1 = min(ys) * frame_h, max(ys) * frame_h

            margin = float(getattr(Config, "DEEPFACE_CROP_MARGIN", 0.20))
            dx = (x1 - x0) * margin
            dy = (y1 - y0) * margin

            return self._clip_bbox(x0 - dx, y0 - dy, x1 + dx, y1 + dy, frame_w, frame_h)
        except Exception:
            return None

    @staticmethod
    def _crop(frame_bgr: np.ndarray, bbox: Tuple[int, int, int, int]) -> np.ndarray:
        x0, y0, x1, y1 = bbox
        return frame_bgr[y0:y1, x0:x1].copy()

    # -------------------------------------------------------------------------
    # Head pose (SolvePnP) + Euler conversion
    # -------------------------------------------------------------------------
    @staticmethod
    def _rotation_matrix_to_euler_deg(rmat: np.ndarray) -> Tuple[float, float, float]:
        r00, r01, r02 = rmat[0, 0], rmat[0, 1], rmat[0, 2]
        r10, r11, r12 = rmat[1, 0], rmat[1, 1], rmat[1, 2]
        r20, r21, r22 = rmat[2, 0], rmat[2, 1], rmat[2, 2]

        sy = math.sqrt(r00 * r00 + r10 * r10)
        singular = sy < 1e-6

        if not singular:
            pitch = math.atan2(r21, r22)
            yaw = math.atan2(-r20, sy)
            roll = math.atan2(r10, r00)
        else:
            pitch = math.atan2(-r12, r11)
            yaw = math.atan2(-r20, sy)
            roll = 0.0

        return (math.degrees(pitch), math.degrees(yaw), math.degrees(roll))

    def compute_head_pose(self, face_landmarks, frame_w: int, frame_h: int) -> Tuple[float, float, float, float]:
        try:
            lm = face_landmarks.landmark

            image_points = np.array([
                (lm[self.NOSE_TIP].x * frame_w, lm[self.NOSE_TIP].y * frame_h),
                (lm[self.CHIN].x * frame_w, lm[self.CHIN].y * frame_h),
                (lm[self.LEFT_EYE_OUTER].x * frame_w, lm[self.LEFT_EYE_OUTER].y * frame_h),
                (lm[self.RIGHT_EYE_OUTER].x * frame_w, lm[self.RIGHT_EYE_OUTER].y * frame_h),
                (lm[self.LEFT_MOUTH].x * frame_w, lm[self.LEFT_MOUTH].y * frame_h),
                (lm[self.RIGHT_MOUTH].x * frame_w, lm[self.RIGHT_MOUTH].y * frame_h),
            ], dtype=np.float64)

            model_points = np.array([
                (0.0, 0.0, 0.0),
                (0.0, -63.6, -12.5),
                (-43.3, 32.7, -26.0),
                (43.3, 32.7, -26.0),
                (-28.9, -28.9, -24.1),
                (28.9, -28.9, -24.1),
            ], dtype=np.float64)

            focal_length = float(frame_w)
            center = (frame_w / 2.0, frame_h / 2.0)

            camera_matrix = np.array([
                [focal_length, 0, center[0]],
                [0, focal_length, center[1]],
                [0, 0, 1]
            ], dtype=np.float64)

            dist_coeffs = np.zeros((4, 1), dtype=np.float64)

            success, rvec, _tvec = cv2.solvePnP(
                model_points,
                image_points,
                camera_matrix,
                dist_coeffs,
                flags=cv2.SOLVEPNP_ITERATIVE
            )
            if not success:
                return 0.0, 0.0, 0.0, 0.0

            rmat, _ = cv2.Rodrigues(rvec)
            pitch, yaw, roll = self._rotation_matrix_to_euler_deg(rmat)
            return float(yaw), float(pitch), float(roll), 1.0

        except Exception as e:
            logger.debug(f"Head pose solvePnP failed: {e}")
            return 0.0, 0.0, 0.0, 0.0

    # -------------------------------------------------------------------------
    # Iris-based gaze (0..1, center=0.5)
    # -------------------------------------------------------------------------
    @staticmethod
    def _safe_ratio(num: float, den: float, default: float = 0.5) -> float:
        if abs(den) < 1e-6:
            return default
        return num / den

    def compute_iris_gaze(self, face_landmarks) -> Tuple[float, float, float]:
        try:
            lm = face_landmarks.landmark

            lx0 = lm[self.EYE_LEFT_OUTER_CORNER].x
            lx1 = lm[self.EYE_LEFT_INNER_CORNER].x
            ly0 = lm[self.EYE_LEFT_UPPER_LID].y
            ly1 = lm[self.EYE_LEFT_LOWER_LID].y

            rx0 = lm[self.EYE_RIGHT_OUTER_CORNER].x
            rx1 = lm[self.EYE_RIGHT_INNER_CORNER].x
            ry0 = lm[self.EYE_RIGHT_UPPER_LID].y
            ry1 = lm[self.EYE_RIGHT_LOWER_LID].y

            left_iris = np.mean([(lm[i].x, lm[i].y) for i in self.LEFT_IRIS], axis=0)
            right_iris = np.mean([(lm[i].x, lm[i].y) for i in self.RIGHT_IRIS], axis=0)

            l_gx = self._safe_ratio(left_iris[0] - min(lx0, lx1), abs(lx1 - lx0), 0.5)
            l_gy = self._safe_ratio(left_iris[1] - min(ly0, ly1), abs(ly1 - ly0), 0.5)

            r_gx = self._safe_ratio(right_iris[0] - min(rx0, rx1), abs(rx1 - rx0), 0.5)
            r_gy = self._safe_ratio(right_iris[1] - min(ry0, ry1), abs(ry1 - ry0), 0.5)

            gaze_h = float(np.clip((l_gx + r_gx) / 2.0, 0.0, 1.0))
            gaze_v = float(np.clip((l_gy + r_gy) / 2.0, 0.0, 1.0))
            return gaze_h, gaze_v, 1.0

        except Exception as e:
            logger.debug(f"Iris gaze failed (fallback to 0.5): {e}")
            return 0.5, 0.5, 0.0

    # -------------------------------------------------------------------------
    # Landmark-based expression (fallback + helpers)
    # -------------------------------------------------------------------------
    def compute_expression_features(self, face_landmarks) -> Dict[str, float]:
        lm = face_landmarks.landmark

        face_height = abs(lm[152].y - lm[10].y)
        if face_height < 1e-6:
            face_height = 1.0

        face_width = abs(lm[self.FACE_WIDTH_RIGHT].x - lm[self.FACE_WIDTH_LEFT].x)
        if face_width < 1e-6:
            face_width = 1.0

        nose_y = lm[1].y
        left_corner_lift = nose_y - lm[self.LIP_CORNER_LEFT].y
        right_corner_lift = nose_y - lm[self.LIP_CORNER_RIGHT].y
        avg_lift = (left_corner_lift + right_corner_lift) / 2.0

        mouth_gap = abs(lm[self.LIP_LOWER_MID].y - lm[self.LIP_UPPER_MID].y)
        mouth_openness = float(np.clip((mouth_gap / face_height) / 0.15, 0, 1))

        left_brow_y = (lm[self.EYEBROW_LEFT_INNER].y + lm[self.EYEBROW_LEFT_OUTER].y) / 2
        right_brow_y = (lm[self.EYEBROW_RIGHT_INNER].y + lm[self.EYEBROW_RIGHT_OUTER].y) / 2
        left_brow_gap = lm[self.EYE_LEFT_TOP].y - left_brow_y
        right_brow_gap = lm[self.EYE_RIGHT_TOP].y - right_brow_y
        avg_brow_gap = (left_brow_gap + right_brow_gap) / 2.0
        eyebrow_raise = float(np.clip((avg_brow_gap / face_height) / 0.06, 0, 1))

        corner_mean_y = (lm[self.LIP_CORNER_LEFT].y + lm[self.LIP_CORNER_RIGHT].y) / 2.0
        mouth_center_y = (lm[self.LIP_UPPER_MID].y + lm[self.LIP_LOWER_MID].y) / 2.0
        smile_curve = (mouth_center_y - corner_mean_y) / face_height
        smile_legacy = float(np.clip((avg_lift / face_height) / 0.08, 0, 1))
        smile_curve_score = float(np.clip(smile_curve / 0.03, 0, 1))
        smile_score = float(np.clip(max(smile_legacy, smile_curve_score), 0, 1))

        lip_drop = max(0.0, (corner_mean_y - mouth_center_y) / face_height)
        lip_drop_score = float(np.clip(lip_drop / 0.04, 0, 1))

        left_obliquity = (lm[self.EYEBROW_LEFT_OUTER].y - lm[self.EYEBROW_LEFT_INNER].y) / face_height
        right_obliquity = (lm[self.EYEBROW_RIGHT_OUTER].y - lm[self.EYEBROW_RIGHT_INNER].y) / face_height
        avg_obliquity = (left_obliquity + right_obliquity) / 2.0
        brow_obliquity_score = float(np.clip(avg_obliquity / 0.18, 0, 1))

        raw_sadness = 0.55 * lip_drop_score + 0.45 * brow_obliquity_score
        if lip_drop_score < 0.5 and brow_obliquity_score < 0.5:
            raw_sadness *= 0.3
        elif lip_drop_score < 0.3 or brow_obliquity_score < 0.3:
            raw_sadness *= 0.5
        sadness_score = float(np.clip(raw_sadness, 0, 1))

        fear_score = 0.0  # default off (kids false positives)

        lip_press_score = float(np.clip(1.0 - mouth_openness, 0, 1))
        left_smile = float(np.clip((left_corner_lift / face_height) / 0.08, 0, 1))
        right_smile = float(np.clip((right_corner_lift / face_height) / 0.08, 0, 1))
        asymmetry = abs(left_smile - right_smile)
        asymmetry_score = float(np.clip(asymmetry / 0.4, 0, 1))
        nervousness_score = float(np.clip(0.55 * lip_press_score + 0.45 * asymmetry_score, 0, 1))

        return {
            "smile_score": smile_score,
            "sadness_score": sadness_score,
            "fear_score": fear_score,
            "nervousness_score": nervousness_score,
            "mouth_openness": mouth_openness,
            "eyebrow_raise": eyebrow_raise,
        }

    # -------------------------------------------------------------------------
    # DeepFace emotion (optional, cropped ROI + EMA)
    # -------------------------------------------------------------------------
    def _lazy_init_deepface(self) -> bool:
        if not self.deepface_enabled:
            return False
        if self._deepface is not None:
            return True
        try:
            from deepface import DeepFace  # type: ignore
            self._deepface = DeepFace
            logger.info("DeepFace enabled for emotion scoring.")
            return True
        except Exception as e:
            logger.warning(f"DeepFace not available, falling back to landmark emotions: {e}")
            self.deepface_enabled = False
            self._deepface = None
            return False

    def _update_emo_ema(self, new_scores: Dict[str, float]) -> Dict[str, float]:
        alpha = float(getattr(Config, "DEEPFACE_EMA_ALPHA", 0.40))
        for k in self._emo_ema:
            self._emo_ema[k] = float(np.clip(
                alpha * new_scores.get(k, 0.0) + (1.0 - alpha) * self._emo_ema[k], 0, 1
            ))
        return dict(self._emo_ema)

    def compute_deepface_emotions(self, face_roi_bgr: np.ndarray) -> Optional[Dict[str, float]]:
        """
        Input MUST be a cropped face ROI (BGR).
        We use detector_backend="skip" so DeepFace does not re-detect faces.
        """
        if not self._lazy_init_deepface():
            return None

        try:
            res = self._deepface.analyze(
                img_path=face_roi_bgr,
                actions=("emotion",),
                detector_backend="skip",
                enforce_detection=False
            )

            if isinstance(res, list) and res:
                res = res[0]
            emo = res.get("emotion", {}) if isinstance(res, dict) else {}
            if not emo:
                return None

            happy = float(emo.get("happy", 0.0)) / 100.0
            sad = float(emo.get("sad", 0.0)) / 100.0
            fear = float(emo.get("fear", 0.0)) / 100.0
            surprise = float(emo.get("surprise", 0.0)) / 100.0

            mapped = {
                "smile_score": float(np.clip(happy, 0, 1)),
                "sadness_score": float(np.clip(sad, 0, 1)),
                "fear_score": float(np.clip(fear, 0, 1)),
                "nervousness_score": float(np.clip(max(fear, 0.5 * surprise), 0, 1)),
            }
            return mapped
        except Exception as e:
            logger.debug(f"DeepFace emotion failed: {e}")
            return None

    # -------------------------------------------------------------------------
    # Per-frame analysis
    # -------------------------------------------------------------------------
    def analyze_frame(self, frame: np.ndarray, frame_number: int) -> Dict:
        h, w = frame.shape[:2]

        result = {
            "frame_number": frame_number,
            "face_detected": False,
            "mesh_detected": False,

            "yaw_angle": 0.0,
            "pitch_angle": 0.0,
            "roll_angle": 0.0,
            "pose_ok": 0.0,

            "gaze_horizontal": 0.5,
            "gaze_vertical": 0.5,
            "gaze_ok": 0.0,

            "smile_score": 0.0,
            "sadness_score": 0.0,
            "fear_score": 0.0,
            "nervousness_score": 0.0,

            "mouth_openness": 0.0,
            "eyebrow_raise": 0.0,
        }

        try:
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # FaceDetection (for bbox + face presence)
            det = self.face_detection.process(rgb_frame)
            self._last_face_bbox_px = None
            if det.detections:
                result["face_detected"] = True
                # pick best detection
                best = max(det.detections, key=lambda d: float(d.score[0]) if d.score else 0.0)
                bbox = self._bbox_from_detection(best, w, h)
                self._last_face_bbox_px = bbox

            # FaceMesh (for pose/gaze/landmarks)
            mesh = self.face_mesh.process(rgb_frame)
            if not mesh.multi_face_landmarks:
                return result

            face_landmarks = mesh.multi_face_landmarks[0]
            result["mesh_detected"] = True

            # If detection bbox missing, fallback bbox from landmarks (helps DeepFace ROI)
            if self._last_face_bbox_px is None:
                self._last_face_bbox_px = self._bbox_from_landmarks(face_landmarks, w, h)

            # Head pose
            yaw, pitch, roll, ok = self.compute_head_pose(face_landmarks, w, h)
            result["yaw_angle"] = yaw
            result["pitch_angle"] = pitch
            result["roll_angle"] = roll
            result["pose_ok"] = ok

            # Iris gaze
            gh, gv, gok = self.compute_iris_gaze(face_landmarks)
            result["gaze_horizontal"] = gh
            result["gaze_vertical"] = gv
            result["gaze_ok"] = gok

            # Landmark expression fallback + helpers
            expr = self.compute_expression_features(face_landmarks)
            result.update(expr)

            # Optional DeepFace emotions (cropped ROI) + EMA smoothing
            if self.deepface_enabled and self._deepface_stride and (frame_number % self._deepface_stride == 0):
                if self._last_face_bbox_px is not None:
                    roi = self._crop(frame, self._last_face_bbox_px)
                    deep = self.compute_deepface_emotions(roi)
                    if deep:
                        ema = self._update_emo_ema(deep)
                        fear_damp = float(getattr(Config, "DEEPFACE_FEAR_DAMP", 1.0))
                        result["smile_score"] = ema["smile_score"]
                        result["sadness_score"] = ema["sadness_score"]
                        result["fear_score"] = float(np.clip(ema["fear_score"] * fear_damp, 0, 1))
                        result["nervousness_score"] = ema["nervousness_score"]
            else:
                # carry EMA forward to avoid flicker
                if self.deepface_enabled and self._deepface is not None:
                    fear_damp = float(getattr(Config, "DEEPFACE_FEAR_DAMP", 1.0))
                    result["smile_score"] = self._emo_ema["smile_score"]
                    result["sadness_score"] = self._emo_ema["sadness_score"]
                    result["fear_score"] = float(np.clip(self._emo_ema["fear_score"] * fear_damp, 0, 1))
                    result["nervousness_score"] = self._emo_ema["nervousness_score"]

            if not self._debug_logged:
                logger.debug(
                    f"Pose/Gaze debug: yaw={result['yaw_angle']:.2f}, pitch={result['pitch_angle']:.2f}, "
                    f"gaze_h={result['gaze_horizontal']:.3f}, gaze_v={result['gaze_vertical']:.3f}, "
                    f"deepface={'on' if (self._deepface is not None) else 'off'}"
                )
                self._debug_logged = True

        except Exception as e:
            logger.debug(f"Frame {frame_number} analysis failed: {e}")

        return result

    # -------------------------------------------------------------------------
    # Attention engagement score
    # -------------------------------------------------------------------------
    def compute_attention_engagement_score(self, frame_results: List[Dict]) -> Tuple[float, Dict]:
        try:
            if not frame_results:
                return 0.0, {}

            total_frames = len(frame_results)
            faces_detected = sum(1 for r in frame_results if r["face_detected"])
            face_detection_ratio = faces_detected / total_frames

            mesh_detected = sum(1 for r in frame_results if r.get("mesh_detected"))
            mesh_detection_ratio = mesh_detected / total_frames

            yaw_thr = float(getattr(Config, "ATTENTION_YAW_THRESHOLD_DEG", 15.0))
            forward_facing_frames = sum(
                1 for r in frame_results
                if r.get("mesh_detected") and abs(r["yaw_angle"]) <= yaw_thr
            )
            forward_facing_ratio = forward_facing_frames / total_frames

            gaze_devs = []
            for r in frame_results:
                if r.get("mesh_detected") and r.get("gaze_ok", 0.0) > 0:
                    h_dev = abs(r["gaze_horizontal"] - 0.5)
                    v_dev = abs(r["gaze_vertical"] - 0.5)
                    gaze_devs.append(math.sqrt(h_dev * h_dev + v_dev * v_dev))

            avg_gaze_deviation = float(np.mean(gaze_devs)) if gaze_devs else 0.5
            gaze_stability = float(1.0 - np.clip(avg_gaze_deviation * 2.0, 0, 1))

            centered_frames = sum(
                1 for r in frame_results
                if r.get("mesh_detected")
                and abs(r["yaw_angle"]) <= min(12.0, yaw_thr)
                and abs(r["gaze_horizontal"] - 0.5) <= 0.12
                and abs(r["gaze_vertical"] - 0.5) <= 0.16
            )
            centered_ratio = centered_frames / total_frames

            yaw_vals = [r["yaw_angle"] for r in frame_results if r.get("mesh_detected")]
            yaw_std = float(np.std(yaw_vals)) if yaw_vals else 30.0
            yaw_stability = float(np.clip(1.0 - (yaw_std / 18.0), 0, 1))

            third = total_frames // 3
            first_ratio = (sum(1 for r in frame_results[:third] if r["face_detected"]) / third) if third > 0 else 0.0
            last_ratio = (sum(1 for r in frame_results[-third:] if r["face_detected"]) / third) if third > 0 else 0.0
            warming_up = bool(last_ratio > first_ratio)

            score = (
                0.15 * face_detection_ratio +
                0.20 * forward_facing_ratio +
                0.30 * centered_ratio +
                0.20 * gaze_stability +
                0.15 * yaw_stability
            )
            if warming_up and first_ratio < 0.5:
                score = min(1.0, score * 1.1)

            score = float(np.clip(score, 0, 1))

            metrics = {
                "face_detection_ratio": float(face_detection_ratio),
                "mesh_detection_ratio": float(mesh_detection_ratio),
                "forward_facing_ratio": float(forward_facing_ratio),
                "yaw_threshold_deg": float(yaw_thr),
                "avg_gaze_deviation": float(avg_gaze_deviation),
                "gaze_stability": float(gaze_stability),
                "centered_ratio": float(centered_ratio),
                "yaw_stability": float(yaw_stability),
                "yaw_std_deg": float(yaw_std),
                "warming_up_trend": bool(warming_up),
                "total_frames_analyzed": int(total_frames),
            }

            logger.info(f"Attention Score: {score:.3f}")
            return score, metrics

        except Exception as e:
            logger.error(f"Attention score computation failed: {e}")
            return 0.0, {}

    # -------------------------------------------------------------------------
    # Expression engagement score
    # -------------------------------------------------------------------------
    def compute_expression_engagement_score(self, frame_results: List[Dict]) -> Tuple[float, Dict]:
        try:
            if not frame_results:
                return 0.0, {}

            face_frames = [r for r in frame_results if r["face_detected"]]
            if not face_frames:
                return 0.0, {"note": "no face detected in any frame"}

            avg_smile = float(np.mean([r["smile_score"] for r in face_frames]))
            avg_sadness = float(np.mean([r["sadness_score"] for r in face_frames]))
            avg_fear = float(np.mean([r["fear_score"] for r in face_frames]))
            avg_nervousness = float(np.mean([r["nervousness_score"] for r in face_frames]))
            avg_mouth = float(np.mean([r["mouth_openness"] for r in face_frames]))
            avg_eyebrow = float(np.mean([r["eyebrow_raise"] for r in face_frames]))

            mouth_active_count = sum(1 for r in face_frames if r["mouth_openness"] > 0.15)
            mouth_activity_ratio = mouth_active_count / len(face_frames)

            calm_confidence = float(np.clip((1.0 - avg_nervousness) * (1.0 - avg_fear), 0, 1))

            n = len(face_frames)
            t = n // 3
            if t > 0:
                first_expr = float(np.mean([r["smile_score"] + r["mouth_openness"] for r in face_frames[:t]]))
                last_expr = float(np.mean([r["smile_score"] + r["mouth_openness"] for r in face_frames[-t:]]))
                expr_warming_up = bool(last_expr > first_expr * 1.2)
            else:
                first_expr, last_expr, expr_warming_up = 0.0, 0.0, False

            raw_score = (
                0.35 * avg_smile +
                0.30 * mouth_activity_ratio +
                0.20 * avg_eyebrow +
                0.15 * calm_confidence
            )
            score = min(1.0, raw_score * 1.10) if expr_warming_up else raw_score
            score = float(np.clip(score, 0, 1))

            metrics = {
                "emotion_profile": {
                    "avg_smile": avg_smile,
                    "avg_sadness": avg_sadness,
                    "avg_fear": avg_fear,
                    "avg_nervousness": avg_nervousness,
                },
                "avg_mouth_openness": avg_mouth,
                "avg_eyebrow_raise": avg_eyebrow,
                "mouth_activity_ratio": float(mouth_activity_ratio),
                "calm_confidence": float(calm_confidence),
                "expression_warming_up": bool(expr_warming_up),
                "first_third_expr_sum": float(first_expr),
                "last_third_expr_sum": float(last_expr),
                "face_frames_count": int(len(face_frames)),
                "deepface_enabled": bool(self._deepface is not None),
                "deepface_stride_frames": int(self._deepface_stride or 0),
            }

            logger.info(
                f"Expression Score: {score:.3f} | smile={avg_smile:.2f} sad={avg_sadness:.2f} "
                f"fear={avg_fear:.2f} nerv={avg_nervousness:.2f}"
            )
            return score, metrics

        except Exception as e:
            logger.error(f"Expression score computation failed: {e}")
            return 0.0, {}

    # -------------------------------------------------------------------------
    # Hearing response score (V2)
    # -------------------------------------------------------------------------
    def compute_hearing_response_score(self, frame_results: List[Dict], cues: List[Dict]) -> Tuple[float, Dict]:
        try:
            if not cues or not self.fps:
                logger.warning("No cues or FPS information for hearing analysis")
                return 0.7, {}

            reaction_times = []
            cues_with_face = 0
            cue_observations = []

            response_tail_s = float(getattr(Config, "HEARING_RESPONSE_TAIL_S", 1.2))
            baseline_pre_s = float(getattr(Config, "HEARING_BASELINE_PRE_S", 0.4))

            yaw_react_deg = float(getattr(Config, "HEARING_YAW_REACT_DEG", 2.5))
            gaze_react = float(getattr(Config, "HEARING_GAZE_REACT", 0.10))

            for cue in cues:
                start_frame = int(cue["t_start"] * self.fps)
                end_frame = int(cue["t_end"] * self.fps)
                expected_side = cue.get("side", "L")

                response_end = min(len(frame_results) - 1, end_frame + int(response_tail_s * self.fps))

                cue_frames = [
                    r for r in frame_results
                    if start_frame <= r["frame_number"] <= response_end and r["face_detected"] and r.get("mesh_detected")
                ]
                if not cue_frames:
                    continue
                cues_with_face += 1

                pre_frames = [
                    r for r in frame_results
                    if max(0, start_frame - int(baseline_pre_s * self.fps)) <= r["frame_number"] < start_frame
                    and r["face_detected"] and r.get("mesh_detected")
                ]
                baseline_source = pre_frames if pre_frames else cue_frames[:max(1, int(0.25 * self.fps))]

                baseline_yaw = float(np.mean([r["yaw_angle"] for r in baseline_source]))
                baseline_gaze = float(np.mean([r.get("gaze_horizontal", 0.5) for r in baseline_source]))

                yaw_series = np.array([r["yaw_angle"] for r in cue_frames], dtype=np.float32)
                gaze_series = np.array([r.get("gaze_horizontal", 0.5) for r in cue_frames], dtype=np.float32)

                yaw_d = yaw_series - baseline_yaw
                gaze_d = gaze_series - baseline_gaze

                yaw_left = float(max(0.0, -float(np.min(yaw_d))))
                yaw_right = float(max(0.0, float(np.max(yaw_d))))
                gaze_left = float(max(0.0, -float(np.min(gaze_d))))
                gaze_right = float(max(0.0, float(np.max(gaze_d))))

                idx_yaw = np.where(np.abs(yaw_d) >= yaw_react_deg)[0]
                idx_gaze = np.where(np.abs(gaze_d) >= gaze_react)[0]
                if idx_yaw.size > 0 or idx_gaze.size > 0:
                    first_idx = int(min(
                        idx_yaw[0] if idx_yaw.size > 0 else 10**9,
                        idx_gaze[0] if idx_gaze.size > 0 else 10**9
                    ))
                    rt = float(first_idx / self.fps)
                    reaction_times.append(rt)
                    reaction_term = float(np.clip(1.0 - (rt / 2.0), 0, 1))
                else:
                    soft = max(
                        float(np.max(np.abs(yaw_d)) / (yaw_react_deg * 2.0 + 1e-6)),
                        float(np.max(np.abs(gaze_d)) / (gaze_react * 2.0 + 1e-6))
                    )
                    reaction_term = float(np.clip(soft, 0, 1))

                max_mouth = float(max((r.get("mouth_openness", 0.0) for r in cue_frames), default=0.0))
                vocal_term = float(np.clip((max_mouth - 0.10) / 0.25, 0, 1))

                cue_observations.append({
                    "expected_side": expected_side,
                    "yaw_left": yaw_left, "yaw_right": yaw_right,
                    "gaze_left": gaze_left, "gaze_right": gaze_right,
                    "reaction_term": reaction_term,
                    "vocal_term": vocal_term,
                })

            if cues_with_face == 0:
                logger.warning("No face detected during cue windows for hearing analysis")
                return 0.7, {}

            def combined_strength(o, side: str) -> float:
                if side == "L":
                    y, g = o["yaw_left"], o["gaze_left"]
                else:
                    y, g = o["yaw_right"], o["gaze_right"]
                yaw_norm = y / 6.0
                gaze_norm = g / 0.12
                return float(max(yaw_norm, gaze_norm))

            expected_sum = float(sum(combined_strength(o, o["expected_side"]) for o in cue_observations))
            opposite_sum = float(sum(combined_strength(o, "R" if o["expected_side"] == "L" else "L") for o in cue_observations))
            mirror_flipped = bool(opposite_sum > expected_sum * 1.15)

            cue_scores = []
            correct_responses = 0

            for o in cue_observations:
                exp = o["expected_side"]
                use_side = ("R" if exp == "L" else "L") if mirror_flipped else exp

                strength = combined_strength(o, use_side)
                direction_term = float(np.clip((strength - 0.5) / 1.2, 0, 1))
                cue_score = float(np.clip(
                    0.35 * direction_term +
                    0.35 * o["reaction_term"] +
                    0.30 * o["vocal_term"],
                    0, 1
                ))
                cue_scores.append(cue_score)
                if strength >= 1.0:
                    correct_responses += 1

            direction_accuracy = correct_responses / cues_with_face
            avg_reaction_time = float(np.mean(reaction_times)) if reaction_times else 1.2
            reaction_score = float(np.clip(1.0 - (avg_reaction_time / 2.0), 0, 1))

            primary_score = float(np.mean(cue_scores)) if cue_scores else 0.0
            secondary_score = float(np.clip(0.35 * direction_accuracy + 0.65 * reaction_score, 0, 1))
            score = float(np.clip(0.75 * primary_score + 0.25 * secondary_score, 0, 1))

            clip_duration = float((self.total_frames / self.fps) if self.fps else 0.0)
            reliability = float(np.clip(cues_with_face / max(1, len(cues)), 0, 1))
            short_clip = bool(clip_duration <= 10.0)

            if short_clip:
                neutral_prior = float(getattr(Config, "HEARING_NEUTRAL_PRIOR", 0.60))
                prior_weight = 0.55 + (0.25 * (1.0 - reliability))
                score = float(np.clip((1.0 - prior_weight) * score + prior_weight * neutral_prior, 0, 1))

            metrics = {
                "direction_accuracy": float(direction_accuracy),
                "correct_responses": int(correct_responses),
                "total_cues": int(len(cues)),
                "cues_with_face": int(cues_with_face),
                "avg_reaction_time": float(avg_reaction_time),
                "reaction_score": float(reaction_score),
                "primary_score": float(primary_score),
                "secondary_score": float(secondary_score),
                "avg_vocal_term": float(np.mean([o["vocal_term"] for o in cue_observations])) if cue_observations else 0.0,
                "mirror_flipped": bool(mirror_flipped),
                "expected_sum": float(expected_sum),
                "opposite_sum": float(opposite_sum),
                "short_clip": bool(short_clip),
                "hearing_reliability": float(reliability),
                "clip_duration_s": float(clip_duration),
            }

            logger.info(f"Hearing Score: {score:.3f}")
            return score, metrics

        except Exception as e:
            logger.error(f"Hearing score computation failed: {e}")
            return 0.0, {}

    # -------------------------------------------------------------------------
    # Main pipeline
    # -------------------------------------------------------------------------
    def analyze_video(self, cues: Optional[List[Dict]] = None) -> Dict:
        if not self.open_video():
            return {
                "attention_score": 0.0,
                "hearing_score": 0.0,
                "expression_score": 0.0,
                "error": "Failed to open video",
            }

        frame_results = []
        frame_number = 0
        stride = int(getattr(Config, "FRAME_STRIDE", 1))
        stride = max(1, stride)

        logger.info(f"Analyzing video: {self.total_frames} frames (stride={stride})")

        try:
            while True:
                ret, frame = self.video_capture.read()
                if not ret:
                    break
                if frame_number % stride == 0:
                    frame_results.append(self.analyze_frame(frame, frame_number))
                frame_number += 1

            attention_score, attention_metrics = self.compute_attention_engagement_score(frame_results)
            hearing_score, hearing_metrics = self.compute_hearing_response_score(frame_results, cues or [])
            expression_score, expression_metrics = self.compute_expression_engagement_score(frame_results)

            return {
                "attention_score": attention_score,
                "hearing_score": hearing_score,
                "expression_score": expression_score,
                "attention_metrics": attention_metrics,
                "hearing_metrics": hearing_metrics,
                "expression_metrics": expression_metrics,
                "total_frames_processed": len(frame_results),
            }

        except Exception as e:
            logger.error(f"Video analysis failed: {e}")
            return {
                "attention_score": 0.0,
                "hearing_score": 0.0,
                "expression_score": 0.0,
                "error": str(e),
            }
        finally:
            self.close_video()


# ---------------------------------------------------------------------------
# Public entry-points (kept compatible)
# ---------------------------------------------------------------------------
def process_face_detection(video_path: str, cues: Optional[List[Dict]] = None) -> float:
    analyzer = VideoAnalyzer(video_path)
    results = analyzer.analyze_video(cues)
    return results.get("attention_score", 0.0)


def analyze_video_complete(video_path: str, cues: Optional[List[Dict]] = None) -> Dict:
    analyzer = VideoAnalyzer(video_path)
    return analyzer.analyze_video(cues)


# ---------------------------------------------------------------------------
# CLI self-test (real video path required; no mock data)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import json
    import argparse

    parser = argparse.ArgumentParser(description="VideoAnalyzer V2.1 (MediaPipe pose/gaze + DeepFace ROI emotions)")
    parser.add_argument("video", help="Path to input video file")
    parser.add_argument("--cues", default=None, help="Optional cues JSON path (list of {t_start,t_end,side})")
    args = parser.parse_args()

    cues_data = None
    if args.cues:
        with open(args.cues, "r", encoding="utf-8") as f:
            cues_data = json.load(f)

    out = analyze_video_complete(args.video, cues=cues_data)
    print(json.dumps(out, indent=2))
