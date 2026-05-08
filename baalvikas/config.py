import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
# Force .env values to override any stale OS/session env vars.
load_dotenv(override=True)

class Config:
    """
    Configuration class to manage all environment variables.
    Provides type-safe access to configuration values with validation.
    """
    
    # Supabase Configuration
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "")
    
    # API Configuration
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "8000"))
    DEBUG_MODE: bool = os.getenv("DEBUG_MODE", "True").lower() == "true"
    
    # File Upload Configuration
    MAX_VIDEO_SIZE_MB: int = int(os.getenv("MAX_VIDEO_SIZE_MB", "100"))
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", "/tmp/uploads"))
    TEMP_DIR: Path = Path(os.getenv("TEMP_DIR", "/tmp/processing"))
    
    # Processing Configuration
    VIDEO_PROCESSING_TIMEOUT: int = int(os.getenv("VIDEO_PROCESSING_TIMEOUT", "120"))
    AUDIO_SAMPLE_RATE: int = int(os.getenv("AUDIO_SAMPLE_RATE", "16000"))
    
    # Model Configuration
    MEDIAPIPE_MIN_DETECTION_CONFIDENCE: float = float(os.getenv("MEDIAPIPE_MIN_DETECTION_CONFIDENCE", "0.2"))
    MEDIAPIPE_MIN_TRACKING_CONFIDENCE: float = float(os.getenv("MEDIAPIPE_MIN_TRACKING_CONFIDENCE", "0.2"))

    # Attention Scoring Configuration
    ATTENTION_YAW_THRESHOLD_DEG: float = float(os.getenv("ATTENTION_YAW_THRESHOLD_DEG", "10"))
    ATTENTION_FACE_PRESENCE_WEIGHT: float = float(os.getenv("ATTENTION_FACE_PRESENCE_WEIGHT", "0.2"))
    ATTENTION_FORWARD_FACING_WEIGHT: float = float(os.getenv("ATTENTION_FORWARD_FACING_WEIGHT", "0.5"))
    ATTENTION_GAZE_STABILITY_WEIGHT: float = float(os.getenv("ATTENTION_GAZE_STABILITY_WEIGHT", "0.3"))
    
    # Groq API Configuration (replaces Gemini)
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")  # Fast, multilingual
    
    # Categorization Thresholds
    THRESHOLD_AT_RISK: float = float(os.getenv("THRESHOLD_AT_RISK", "0.4"))
    THRESHOLD_HIGH_POTENTIAL: float = float(os.getenv("THRESHOLD_HIGH_POTENTIAL", "0.75"))

    # DeepFace Configuration (optional, for emotion analysis)
    USE_DEEPFACE: bool = os.getenv("USE_DEEPFACE", "True").lower() == "true"
    DEEPFACE_SAMPLE_FPS: float = float(os.getenv("DEEPFACE_SAMPLE_FPS", "2.0"))
    DEEPFACE_EMA_ALPHA: float = float(os.getenv("DEEPFACE_EMA_ALPHA", "0.40"))
    DEEPFACE_FEAR_DAMP: float = float(os.getenv("DEEPFACE_FEAR_DAMP", "1.0"))
    DEEPFACE_BACKEND: str = os.getenv("DEEPFACE_BACKEND", "opencv")  # Backend like 'opencv', 'ssd', etc.
    DEEPFACE_CROP_MARGIN: float = float(os.getenv("DEEPFACE_CROP_MARGIN", "0.20"))

    @classmethod
    def validate(cls) -> bool:
        """
        Validate that required configuration values are set.
        Returns True if valid, raises ValueError if not.
        """
        required_fields = [
            ("SUPABASE_URL", cls.SUPABASE_URL),
            ("SUPABASE_ANON_KEY", cls.SUPABASE_ANON_KEY),
        ]
        
        missing_fields = [field for field, value in required_fields if not value]
        
        if missing_fields:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing_fields)}\n"
                f"Please set them in your .env file"
            )
        
        return True
    
    @classmethod
    def ensure_directories(cls):
        """
        Ensure required directories exist.
        """
        cls.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        cls.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    
    @classmethod
    def get_max_video_size_bytes(cls) -> int:
        """
        Get maximum video size in bytes.
        """
        return cls.MAX_VIDEO_SIZE_MB * 1024 * 1024


# Initialize directories on import
Config.ensure_directories()
