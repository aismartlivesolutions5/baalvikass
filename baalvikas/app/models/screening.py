from pydantic import BaseModel, Field, validator
from typing import List, Optional
from datetime import datetime


class CueData(BaseModel):
    """
    Audio cue data for hearing response testing.
    Timestamps when left/right beeps were played.
    """
    t_start: float = Field(..., description="Start time of cue in seconds", ge=0)
    t_end: float = Field(..., description="End time of cue in seconds", ge=0)
    side: str = Field(..., description="Side of beep: 'L' or 'R'")
    
    @validator('side')
    def validate_side(cls, v):
        if v not in ['L', 'R']:
            raise ValueError("Side must be 'L' or 'R'")
        return v
    
    @validator('t_end')
    def validate_time_range(cls, v, values):
        if 't_start' in values and v <= values['t_start']:
            raise ValueError("t_end must be greater than t_start")
        return v


class ScreeningRequest(BaseModel):
    """
    Request model for screening analysis endpoint.
    Sent by mobile app after recording.
    Covers toddlers (19-36m) and preschool/school-age (37-72m).
    Children 0-18m are routed to the infant checklist, not here.
    """
    child_id: str = Field(..., description="Child's unique identifier")
    worker_id: str = Field(..., description="Worker's unique identifier")
    age_months: int = Field(..., description="Child's age in months", ge=19, le=72)  # 19-72 months (toddler to school-age)
    cues: List[CueData] = Field(..., description="List of audio cue timestamps")
    capture_lat: float = Field(..., description="GPS latitude of capture location")
    capture_lng: float = Field(..., description="GPS longitude of capture location")
    
    @validator('age_months')
    def validate_age(cls, v):
        if v < 19 or v > 72:
            raise ValueError("Age must be between 19 and 72 months (video screening covers toddlers to school-age)")
        return v
    
    class Config:
        schema_extra = {
            "example": {
                "child_id": "CHILD_001",
                "worker_id": "WORKER_123",
                "age_months": 48,
                "cues": [
                    {"t_start": 5.0, "t_end": 7.0, "side": "L"},
                    {"t_start": 15.0, "t_end": 17.0, "side": "R"}
                ],
                "capture_lat": 17.385044,
                "capture_lng": 78.486671
            }
        }


class ScreeningResponse(BaseModel):
    """
    Response model for screening analysis.
    Returned to mobile app after processing.
    """
    speech_language_score: float = Field(..., description="Speech score (0-1)", ge=0, le=1)
    attention_engagement_score: float = Field(..., description="Attention score (0-1)", ge=0, le=1)
    hearing_response_score: float = Field(..., description="Hearing score (0-1)", ge=0, le=1)
    expression_engagement_score: Optional[float] = Field(None, description="Expression score (0-1)", ge=0, le=1)
    final_category: str = Field(..., description="Risk category")
    top_reasons: List[str] = Field(..., description="Key indicators observed")
    output_summary: str = Field(..., description="Summary of screening results")
    recommendations_worker_te: str = Field(..., description="Recommendations for worker in Telugu")
    recommendations_parent_te: str = Field(..., description="Recommendations for parent in Telugu")
    recommendations_doctor_te: str = Field("", description="Doctor referral recommendation in Telugu")
    prediction_method: Optional[str] = Field(None, description="Prediction source: ML_MODEL or RULE_BASED")
    session_id: Optional[str] = Field(None, description="Screening session ID from database")
    
    @validator('final_category')
    def validate_category(cls, v):
        allowed = ['LOW_RISK', 'MEDIUM_RISK', 'HIGH_RISK']
        if v not in allowed:
            raise ValueError(f"Category must be one of: {', '.join(allowed)}")
        return v
    
    class Config:
        schema_extra = {
            "example": {
                "speech_language_score": 0.75,
                "attention_engagement_score": 0.82,
                "hearing_response_score": 0.68,
                "expression_engagement_score": 0.71,
                "final_category": "LOW_RISK",
                "top_reasons": [
                    "Good eye contact maintained",
                    "Clear speech responses",
                    "Quick reaction to sound cues"
                ],
                "output_summary": "Child shows age-appropriate development",
                "recommendations_worker_te": "రోజువారీ మాట్లాడే కార్యకలాపాలు కొనసాగించండి",
                "recommendations_parent_te": "ప్రతిరోజూ 10 నిమిషాలు మాట్లాడే అభ్యాసం చేయండి",
                "prediction_method": "ML_MODEL",
                "session_id": "SESSION_001"
            }
        }


class ScreeningMetrics(BaseModel):
    """
    Detailed metrics from video/audio analysis.
    Internal model for processing pipeline.
    """
    # Attention metrics
    face_detected_ratio: float = Field(..., description="Ratio of frames with face detected")
    average_gaze_score: float = Field(..., description="Average gaze direction score")
    attention_stability: float = Field(..., description="Consistency of attention over time")
    
    # Speech metrics
    speech_clarity_score: float = Field(..., description="Speech clarity from audio analysis")
    vocalization_ratio: float = Field(..., description="Ratio of time with vocalization")
    
    # Hearing metrics
    head_turn_detected: bool = Field(..., description="Whether head turn was detected")
    response_latency: Optional[float] = Field(None, description="Average response time to cues")
    
    # Behavioral indicators
    shyness_indicators: List[str] = Field(default_factory=list, description="Signs of shyness vs delay")
    temporal_progression: Optional[dict] = Field(None, description="Changes over time in session")
    
    class Config:
        schema_extra = {
            "example": {
                "face_detected_ratio": 0.85,
                "average_gaze_score": 0.72,
                "attention_stability": 0.68,
                "speech_clarity_score": 0.75,
                "vocalization_ratio": 0.45,
                "head_turn_detected": True,
                "response_latency": 1.2,
                "shyness_indicators": ["warming_up_trend", "improving_engagement"],
                "temporal_progression": {
                    "first_third": 0.5,
                    "middle_third": 0.7,
                    "final_third": 0.8
                }
            }
        }