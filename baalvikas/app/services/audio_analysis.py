import librosa
import numpy as np
from pathlib import Path
from typing import Dict, List, Tuple
from loguru import logger

from config import Config


class AudioAnalyzer:
    """
    Complete audio analysis for speech & language scoring.
    
    Extracted features
    ------------------
    Acoustic (energy / spectral)
        RMS Energy          – volume / loudness
        Zero-Crossing Rate  – speech clarity vs noise
        Spectral Centroid   – frequency brightness
        Silence Ratio       – proportion of silent frames

    Prosodic
        Pitch Variation     – F0 std-dev (intra-utterance expressiveness)
        Pitch Range         – F0 max − min (overall dynamic range)

    Segmental / temporal  (NEW)
        Utterance Count     – number of discrete speech bursts
        Speech Rate         – estimated syllables / second
        Vocalization Ratio  – active-speech time as a fraction of total audio
    """
    
    # ── tuning constants ──────────────────────────────────────────────────────
    # RMS threshold below which a frame is "silent"
    SILENCE_THRESHOLD: float = 0.02
    # Minimum gap (in frames) between two speech segments to count as separate utterances
    MIN_SEGMENT_GAP: int = 8          # ≈ 0.5 s at default hop_length / 16 kHz
    # Minimum segment length (frames) to qualify as an utterance
    MIN_SEGMENT_LEN: int = 4          # ≈ 0.25 s
    # Amplitude prominence threshold for counting syllable peaks
    SYLLABLE_PEAK_PROMINENCE: float = 0.015

    def __init__(self, audio_path: str):
        self.audio_path = audio_path
        self.y  = None   # audio signal
        self.sr = None   # sample rate
        
    # -------------------------------------------------------------------------
    # Load
    # -------------------------------------------------------------------------
    def load_audio(self) -> bool:
        try:
            self.y, self.sr = librosa.load(self.audio_path, sr=Config.AUDIO_SAMPLE_RATE)
            logger.info(f"Audio loaded: {len(self.y)} samples at {self.sr} Hz")
            return True
        except Exception as e:
            logger.error(f"Failed to load audio: {e}")
            return False

    # -------------------------------------------------------------------------
    # Low-level feature extractors (unchanged public interface)
    # -------------------------------------------------------------------------
    def extract_rms_energy(self) -> Tuple[np.ndarray, float]:
        try:
            rms      = librosa.feature.rms(y=self.y)[0]
            rms_mean = float(np.mean(rms))
            logger.debug(f"RMS Energy – Mean: {rms_mean:.4f}, Std: {np.std(rms):.4f}")
            return rms, rms_mean
        except Exception as e:
            logger.error(f"RMS extraction failed: {e}")
            return np.array([0.0]), 0.0
    
    def extract_zero_crossing_rate(self) -> Tuple[np.ndarray, float]:
        try:
            zcr      = librosa.feature.zero_crossing_rate(y=self.y)[0]
            zcr_mean = float(np.mean(zcr))
            logger.debug(f"ZCR – Mean: {zcr_mean:.4f}")
            return zcr, zcr_mean
        except Exception as e:
            logger.error(f"ZCR extraction failed: {e}")
            return np.array([0.0]), 0.0
    
    def extract_spectral_centroid(self) -> Tuple[np.ndarray, float]:
        try:
            centroid      = librosa.feature.spectral_centroid(y=self.y, sr=self.sr)[0]
            centroid_mean = float(np.mean(centroid))
            logger.debug(f"Spectral Centroid – Mean: {centroid_mean:.2f} Hz")
            return centroid, centroid_mean
        except Exception as e:
            logger.error(f"Spectral centroid extraction failed: {e}")
            return np.array([0.0]), 0.0
    
    def extract_silence_ratio(self, rms: np.ndarray) -> float:
        try:
            silence_frames = int(np.sum(rms < self.SILENCE_THRESHOLD))
            total_frames   = len(rms)
            ratio          = silence_frames / total_frames if total_frames > 0 else 1.0
            logger.debug(f"Silence Ratio: {ratio:.2%}")
            return float(ratio)
        except Exception as e:
            logger.error(f"Silence ratio calculation failed: {e}")
            return 1.0
    
    def extract_pitch_variation(self) -> Tuple[float, float]:
        """
        Extract pitch std-dev AND range (max − min).
        
        Returns:
            (pitch_std, pitch_range)  – both in Hz; 0.0 if no valid pitches
        """
        try:
            pitches, magnitudes = librosa.piptrack(y=self.y, sr=self.sr)
            
            pitch_values: List[float] = []
            for t in range(pitches.shape[1]):
                idx   = magnitudes[:, t].argmax()
                pitch = pitches[idx, t]
                if pitch > 0:
                    pitch_values.append(float(pitch))
            
            if pitch_values:
                pitch_std   = float(np.std(pitch_values))
                pitch_range = float(np.max(pitch_values) - np.min(pitch_values))
                logger.debug(f"Pitch – Std: {pitch_std:.2f} Hz, Range: {pitch_range:.2f} Hz")
                return pitch_std, pitch_range
            else:
                logger.warning("No valid pitch values detected")
                return 0.0, 0.0
                
        except Exception as e:
            logger.error(f"Pitch extraction failed: {e}")
            return 0.0, 0.0

    # -------------------------------------------------------------------------
    # NEW: segmental / temporal features
    # -------------------------------------------------------------------------
    def detect_speech_segments(self, rms: np.ndarray) -> List[Tuple[int, int]]:
        """
        Simple energy-based VAD: group consecutive frames above SILENCE_THRESHOLD
        into segments, filtering out very short bursts and merging segments
        separated by gaps shorter than MIN_SEGMENT_GAP.

        Returns
        -------
        List of (start_frame, end_frame) tuples, one per detected utterance.
        """
        above = rms >= self.SILENCE_THRESHOLD  # boolean mask

        segments: List[Tuple[int, int]] = []
        in_segment = False
        seg_start  = 0

        for i, active in enumerate(above):
            if active and not in_segment:
                seg_start  = i
                in_segment = True
            elif not active and in_segment:
                if (i - seg_start) >= self.MIN_SEGMENT_LEN:
                    segments.append((seg_start, i))
                in_segment = False

        # close any trailing segment
        if in_segment and (len(above) - seg_start) >= self.MIN_SEGMENT_LEN:
            segments.append((seg_start, len(above)))

        # ── merge segments that are very close together ──
        merged: List[Tuple[int, int]] = []
        for seg in segments:
            if merged and (seg[0] - merged[-1][1]) < self.MIN_SEGMENT_GAP:
                merged[-1] = (merged[-1][0], seg[1])   # extend previous
            else:
                merged.append(seg)

        logger.debug(f"Speech segments detected: {len(merged)}")
        return merged

    def estimate_speech_rate(self, rms: np.ndarray, segments: List[Tuple[int, int]]) -> float:
        """
        Estimate syllables per second using RMS peak counting within speech segments.

        Approach: within each segment, count local maxima whose prominence exceeds
        SYLLABLE_PEAK_PROMINENCE.  Each peak ≈ one syllable nucleus.

        Returns
        -------
        Estimated syllables / second.  0.0 when no speech is detected.
        """
        if not segments:
            return 0.0

        hop_length = 512                           # librosa default
        total_syllables = 0
        total_speech_frames = 0

        for start, end in segments:
            seg_rms = rms[start:end]
            if len(seg_rms) < 3:
                continue

            total_speech_frames += len(seg_rms)

            # find local maxima (simple: value > both neighbours)
            peaks = []
            for i in range(1, len(seg_rms) - 1):
                if seg_rms[i] > seg_rms[i - 1] and seg_rms[i] > seg_rms[i + 1]:
                    peaks.append(i)

            # filter by prominence (peak value − surrounding min within ±3 frames)
            for p in peaks:
                window_start = max(0, p - 3)
                window_end   = min(len(seg_rms), p + 4)
                local_min    = np.min(seg_rms[window_start:window_end])
                if (seg_rms[p] - local_min) >= self.SYLLABLE_PEAK_PROMINENCE:
                    total_syllables += 1

        # convert frames → seconds
        seconds_per_frame = hop_length / self.sr if self.sr else 0.032
        total_speech_secs = total_speech_frames * seconds_per_frame

        if total_speech_secs < 0.1:
            return 0.0

        rate = total_syllables / total_speech_secs
        logger.debug(f"Speech rate: {rate:.2f} syl/s  ({total_syllables} syllables in {total_speech_secs:.2f} s)")
        return float(rate)

    def compute_vocalization_ratio(self, rms: np.ndarray, segments: List[Tuple[int, int]]) -> float:
        """
        Fraction of total audio that contains active speech.
        """
        if not segments or len(rms) == 0:
            return 0.0
        active_frames = sum(end - start for start, end in segments)
        return float(np.clip(active_frames / len(rms), 0, 1))

    # -------------------------------------------------------------------------
    # Final composite score
    # -------------------------------------------------------------------------
    def compute_speech_language_score(self) -> Tuple[float, Dict]:
        """
        Compute speech & language score from all features.

        Scoring breakdown
        -----------------
        Component                  Weight   Rationale
        ─────────────────────────  ───────  ─────────────────────────────────────
        vocalization_ratio         0.25     Did the child actually speak?
        utterance_count_norm       0.20     How many distinct attempts?
        speech_rate_norm           0.15     Fluency / articulation speed
        pitch_expressiveness       0.15     Prosodic variation → language complexity
        spectral_clarity           0.10     Frequency content → articulation quality
        zcr_clarity                0.10     Clean vs fragmented signal
        silence_penalty            ×0.85    Up to 15 % penalty for >50 % silence
        warming_up_bonus           ×1.10    Shy child who starts speaking later

        All component terms are normalised to [0, 1] before weighting.
        """
        try:
            # ── extract all features ──
            rms, rms_mean                    = self.extract_rms_energy()
            zcr, zcr_mean                    = self.extract_zero_crossing_rate()
            centroid, centroid_mean          = self.extract_spectral_centroid()
            silence_ratio                    = self.extract_silence_ratio(rms)
            pitch_std, pitch_range           = self.extract_pitch_variation()
            segments                         = self.detect_speech_segments(rms)
            utterance_count                  = len(segments)
            speech_rate                      = self.estimate_speech_rate(rms, segments)
            vocalization_ratio               = self.compute_vocalization_ratio(rms, segments)

            # ── normalise each feature to [0, 1] ──

            # 1. Vocalization ratio – already [0, 1]
            voc_term = vocalization_ratio

            # 2. Utterance count – for a 20-30 s clip, 3-6 utterances is healthy
            #    normalise so that 5 utterances → 1.0
            utt_term = float(np.clip(utterance_count / 5.0, 0, 1))

            # 3. Speech rate – healthy 3-5 yr old: ~3-5 syl/s
            #    4.0 syl/s → 1.0
            rate_term = float(np.clip(speech_rate / 4.0, 0, 1))

            # 4. Pitch expressiveness – use BOTH std and range
            #    Healthy range for young children: std ~40-80 Hz, range ~100-200 Hz
            pitch_std_term   = float(np.clip(pitch_std   / 80.0,  0, 1))
            pitch_range_term = float(np.clip(pitch_range / 200.0, 0, 1))
            pitch_expr_term  = 0.6 * pitch_std_term + 0.4 * pitch_range_term

            # 5. Spectral clarity (centroid) – higher = clearer articulation
            cent_term = float(np.clip((centroid_mean - 900) / 1500, 0, 1))

            # 6. ZCR clarity – target ~0.08; too high = noise
            zcr_term = float(1.0 - np.clip(abs(zcr_mean - 0.08) / 0.08, 0, 1))

            # ── weighted combination ──
            raw_score = (
                0.25 * voc_term        +
                0.20 * utt_term        +
                0.15 * rate_term       +
                0.15 * pitch_expr_term +
                0.10 * cent_term       +
                0.10 * zcr_term        # sums to 0.95; remaining 0.05 is absorbed by penalties/bonuses
            )

            # ── silence penalty: if silence > 50 % of audio, scale down ──
            silence_penalty = 1.0
            if silence_ratio > 0.50:
                # linear ramp: 50 % silence → ×1.0, 100 % silence → ×0.85
                silence_penalty = 1.0 - 0.15 * ((silence_ratio - 0.50) / 0.50)

            score = raw_score * silence_penalty

            # ── warming-up bonus: speech activity increases over the clip ──
            # Split RMS into halves; if second half has >25 % more speech frames → bonus
            half = len(rms) // 2
            if half > 0:
                first_active = float(np.sum(rms[:half] >= self.SILENCE_THRESHOLD))
                last_active  = float(np.sum(rms[half:]  >= self.SILENCE_THRESHOLD))
                if first_active > 0 and (last_active / first_active) > 1.25:
                    score = min(1.0, score * 1.10)
                    logger.debug("Warming-up bonus applied to speech score")

            score = float(np.clip(score, 0, 1))

            # ── feature dict (full audit trail) ──
            features = {
                # raw
                "rms_mean":              float(rms_mean),
                "zcr_mean":              float(zcr_mean),
                "spectral_centroid_mean": float(centroid_mean),
                "silence_ratio":         float(silence_ratio),
                "pitch_std":             float(pitch_std),
                "pitch_range":           float(pitch_range),
                # segmental (new)
                "utterance_count":       utterance_count,
                "speech_rate_syl_per_s": float(speech_rate),
                "vocalization_ratio":    float(vocalization_ratio),
                # normalised terms
                "voc_term":              float(voc_term),
                "utt_term":              float(utt_term),
                "rate_term":             float(rate_term),
                "pitch_expr_term":       float(pitch_expr_term),
                "cent_term":             float(cent_term),
                "zcr_term":              float(zcr_term),
                # modifiers
                "raw_score":             float(raw_score),
                "silence_penalty":       float(silence_penalty),
            }
            
            logger.info(f"Speech Language Score: {score:.3f}")
            logger.debug(f"Feature breakdown: {features}")
            return score, features
            
        except Exception as e:
            logger.error(f"Speech score computation failed: {e}")
            return 0.0, {}
    
    # -------------------------------------------------------------------------
    # High-level entry point
    # -------------------------------------------------------------------------
    def analyze(self) -> Dict:
        if not self.load_audio():
            return {"speech_score": 0.0, "error": "Failed to load audio"}
        
        score, features = self.compute_speech_language_score()
        return {"speech_score": score, "features": features}


# ---------------------------------------------------------------------------
# Module-level helper (used by media_processing.py)
# ---------------------------------------------------------------------------
def process_audio_from_video(video_path: str) -> Dict[str, float]:
    """
    Extract audio from video, run full speech analysis, return scores.
    """
    try:
        from app.services.media_processing import MediaProcessingService
        
        audio_path = MediaProcessingService.extract_audio_from_video(video_path)
        
        if not audio_path or not Path(audio_path).exists():
            logger.error("Audio extraction failed")
            return {"speech_score": 0.0, "hearing_score": 0.0, "error": "Audio extraction failed"}
        
        analyzer = AudioAnalyzer(audio_path)
        results  = analyzer.analyze()
        results["hearing_score"] = 0.7  # placeholder – real value comes from video analysis
        
        logger.info(f"Audio analysis complete: speech_score={results.get('speech_score', 0):.3f}")
        return results
        
    except Exception as e:
        logger.error(f"Audio processing failed: {e}")
        return {"speech_score": 0.0, "hearing_score": 0.0, "error": str(e)}