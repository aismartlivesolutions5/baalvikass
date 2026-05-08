import cv2
import moviepy.editor as mp
from pathlib import Path
from typing import Dict, Optional, List
from loguru import logger

from config import Config


class MediaProcessingService:
    """
    Media processing service for video and audio extraction.
    Coordinates between video analysis and audio analysis.
    """

    @staticmethod
    def extract_audio_from_video(video_path: str) -> Optional[str]:
        try:
            video_path_obj = Path(video_path)
            if not video_path_obj.exists():
                logger.error(f"Video file not found: {video_path}")
                return None

            audio_path = video_path_obj.with_suffix('.wav')
            logger.info(f"Extracting audio from: {video_path}")

            video_clip = mp.VideoFileClip(str(video_path))
            if video_clip.audio is None:
                logger.error("Video has no audio track")
                video_clip.close()
                return None

            audio_clip = video_clip.audio
            audio_clip.write_audiofile(
                str(audio_path),
                fps=Config.AUDIO_SAMPLE_RATE,
                nbytes=2,
                codec='pcm_s16le',
                logger=None
            )
            audio_clip.close()
            video_clip.close()

            logger.info(f"Audio extracted successfully: {audio_path}")
            return str(audio_path)

        except Exception as e:
            logger.error(f"Audio extraction failed: {e}")
            return None

    @staticmethod
    def get_video_metadata(video_path: str) -> Dict:
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                logger.error(f"Failed to open video: {video_path}")
                return {}

            metadata = {
                "width":       int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                "height":      int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                "fps":         float(cap.get(cv2.CAP_PROP_FPS)),
                "frame_count": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
                "duration":    float(cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)),
            }
            cap.release()
            logger.debug(f"Video metadata: {metadata}")
            return metadata

        except Exception as e:
            logger.error(f"Failed to get video metadata: {e}")
            return {}

    @staticmethod
    def sanitize_cues(cues: List[Dict], video_duration: float) -> List[Dict]:
        """
        Keep only cues that are valid for this specific video.
        Invalid cues are skipped instead of dropping the full cue set.
        """
        valid_cues: List[Dict] = []
        try:
            for cue in cues:
                t_start = cue.get("t_start", 0)
                t_end = cue.get("t_end", 0)
                side = cue.get("side")

                if side not in ("L", "R"):
                    logger.warning(f"Invalid cue side: {side!r}")
                    continue

                if t_start < 0 or t_end > video_duration:
                    logger.warning(f"Cue timestamp out of range: {t_start}-{t_end}s (duration: {video_duration}s)")
                    continue
                if t_start >= t_end:
                    logger.warning(f"Invalid cue: start >= end ({t_start} >= {t_end})")
                    continue

                valid_cues.append({"t_start": t_start, "t_end": t_end, "side": side})

        except Exception as e:
            logger.error(f"Cue sanitization failed: {e}")
            return []

        if len(valid_cues) != len(cues):
            logger.warning(f"Using {len(valid_cues)}/{len(cues)} valid cues after sanitization")
        return valid_cues

    @staticmethod
    def process_video_complete(
        video_path: str,
        cues: Optional[List[Dict]] = None
    ) -> Dict:
        """
        Complete video + audio processing pipeline.

        Coordinates:
            1. Video metadata extraction
            2. Audio extraction
            3. Video analysis  -> attention_score, hearing_score, expression_score
            4. Audio analysis  -> speech_language_score

        Returns all scores, all sub-metrics, emotion_profile, video metadata,
        AND file paths for ML model integration.
        """
        try:
            logger.info(f"Starting complete media processing: {video_path}")

            # ── metadata ──
            metadata = MediaProcessingService.get_video_metadata(video_path)
            if not metadata:
                return {"error": "Failed to read video metadata"}

            # ── cue validation ──
            if cues:
                cues = MediaProcessingService.sanitize_cues(cues, metadata["duration"])
                if not cues:
                    logger.warning("No valid cues for this video, proceeding without cues")
                    cues = None

            # ── audio extraction ──
            audio_path = MediaProcessingService.extract_audio_from_video(video_path)

            # ── imports ──
            from app.services.face_detection  import analyze_video_complete
            from app.services.audio_analysis  import AudioAnalyzer

            # ── video analysis (attention + hearing + expression) ──
            logger.info("Starting video analysis...")
            video_results = analyze_video_complete(video_path, cues)

            attention_score  = video_results.get("attention_score",  0.0)
            hearing_score    = video_results.get("hearing_score",    0.0)
            expression_score = video_results.get("expression_score", 0.0)

            # ── pull emotion profile out of expression_metrics ──
            expression_metrics = video_results.get("expression_metrics", {})
            emotion_profile    = expression_metrics.get("emotion_profile", {
                "avg_smile": 0.0, "avg_sadness": 0.0,
                "avg_fear": 0.0, "avg_nervousness": 0.0
            })

            # ── audio analysis (speech) ──
            speech_score   = 0.0
            audio_features = {}

            if audio_path and Path(audio_path).exists():
                logger.info("Starting audio analysis...")
                audio_analyzer = AudioAnalyzer(audio_path)
                audio_results  = audio_analyzer.analyze()
                speech_score   = audio_results.get("speech_score", 0.0)
                audio_features = audio_results.get("features", {})
            else:
                logger.warning("Audio analysis skipped – no audio extracted")

            # ── combine ──
            results = {
                # ═══ SCORES ═══
                "speech_language_score":       speech_score,
                "attention_engagement_score":  attention_score,
                "hearing_response_score":      hearing_score,
                "expression_engagement_score": expression_score,
                
                # ═══ EMOTION PROFILE ═══
                "emotion_profile":             emotion_profile,
                
                # ═══ FILE PATHS FOR ML MODEL ═══  ← ADDED
                "video_path":                  video_path,
                "audio_path":                  audio_path,
                
                # ═══ METRICS ═══
                "video_metadata":     metadata,
                "attention_metrics":  video_results.get("attention_metrics",  {}),
                "hearing_metrics":    video_results.get("hearing_metrics",    {}),
                "expression_metrics": expression_metrics,
                "audio_features":     audio_features,
                "frames_processed":   video_results.get("total_frames_processed", 0),
            }

            logger.info(
                f"Processing complete – Speech: {speech_score:.3f}, "
                f"Attention: {attention_score:.3f}, Hearing: {hearing_score:.3f}, "
                f"Expression: {expression_score:.3f}  |  "
                f"Emotions: smile={emotion_profile.get('avg_smile',0):.2f} "
                f"sad={emotion_profile.get('avg_sadness',0):.2f} "
                f"fear={emotion_profile.get('avg_fear',0):.2f} "
                f"nerv={emotion_profile.get('avg_nervousness',0):.2f}"
            )
            return results

        except Exception as e:
            logger.error(f"Media processing failed: {e}")
            return {
                "error":                       str(e),
                "speech_language_score":       0.0,
                "attention_engagement_score":  0.0,
                "hearing_response_score":      0.0,
                "expression_engagement_score": 0.0,
                "emotion_profile":             {
                    "avg_smile": 0.0, "avg_sadness": 0.0,
                    "avg_fear": 0.0, "avg_nervousness": 0.0
                },
                "video_path":                  video_path,    # ← ADDED
                "audio_path":                  None,           # ← ADDED
            }


# Legacy helper
def process_video_for_features(video_filename: str, cues: list) -> Dict[str, float]:
    from app.services.face_detection import process_face_detection
    attention_score = process_face_detection(video_filename, cues)
    return {"attention_score": attention_score}
