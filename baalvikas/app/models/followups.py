from pydantic import BaseModel, Field, validator
from typing import Optional, List
from datetime import datetime


class FollowUp(BaseModel):
    """
    Follow-up record for AT_RISK children.
    """
    session_id: str = Field(..., description="Original screening session ID")
    child_id: str = Field(..., description="Child's unique identifier")
    child_name: str = Field(..., description="Child's name")
    age_months: int = Field(..., description="Child's age in months")
    screened_at: datetime = Field(..., description="When screening was conducted")
    final_category: str = Field(..., description="Screening category")
    top_reasons: List[str] = Field(..., description="Key indicators from screening")
    followup_required: bool = Field(..., description="Whether follow-up is needed")
    followup_completed: bool = Field(default=False, description="Whether follow-up is done")
    followup_date: Optional[datetime] = Field(None, description="When follow-up was conducted")
    followup_notes: Optional[str] = Field(None, description="Follow-up notes")
    
    class Config:
        orm_mode = True
        schema_extra = {
            "example": {
                "session_id": "SESSION_001",
                "child_id": "CHILD_001",
                "child_name": "రాము",
                "age_months": 48,
                "screened_at": "2025-01-15T10:30:00",
                "final_category": "AT_RISK",
                "top_reasons": [
                    "Limited speech responses",
                    "Low attention span"
                ],
                "followup_required": True,
                "followup_completed": False,
                "followup_date": None,
                "followup_notes": None
            }
        }


class FollowUpListResponse(BaseModel):
    """
    Response model for listing follow-ups in a center.
    """
    followups: List[FollowUp] = Field(..., description="List of follow-up cases")
    total_count: int = Field(..., description="Total number of follow-ups")
    pending_count: int = Field(..., description="Number of pending follow-ups")
    completed_count: int = Field(..., description="Number of completed follow-ups")
    center_id: str = Field(..., description="Center ID")
    
    class Config:
        schema_extra = {
            "example": {
                "followups": [
                    {
                        "session_id": "SESSION_001",
                        "child_id": "CHILD_001",
                        "child_name": "రాము",
                        "age_months": 48,
                        "screened_at": "2025-01-15T10:30:00",
                        "final_category": "AT_RISK",
                        "top_reasons": ["Limited speech"],
                        "followup_required": True,
                        "followup_completed": False
                    }
                ],
                "total_count": 1,
                "pending_count": 1,
                "completed_count": 0,
                "center_id": "CENTER_001"
            }
        }


class FollowUpSubmit(BaseModel):
    """
    Request model for submitting follow-up notes.
    """
    session_id: str = Field(..., description="Screening session ID")
    followup_notes: str = Field(..., description="Follow-up observations and notes", min_length=10)
    followup_completed: bool = Field(default=True, description="Mark as completed")
    
    @validator('followup_notes')
    def validate_notes(cls, v):
        if len(v.strip()) < 10:
            raise ValueError("Follow-up notes must be at least 10 characters")
        return v.strip()
    
    class Config:
        schema_extra = {
            "example": {
                "session_id": "SESSION_001",
                "followup_notes": "Child showed improvement in speech. Recommended continued exercises with parents. Will monitor progress next month.",
                "followup_completed": True
            }
        }


class FollowUpResponse(BaseModel):
    """
    Response after submitting follow-up.
    """
    session_id: str = Field(..., description="Session ID")
    followup_completed: bool = Field(..., description="Completion status")
    followup_date: datetime = Field(..., description="Follow-up completion timestamp")
    message: str = Field(..., description="Success message")
    
    class Config:
        schema_extra = {
            "example": {
                "session_id": "SESSION_001",
                "followup_completed": True,
                "followup_date": "2025-01-29T14:30:00",
                "message": "Follow-up submitted successfully"
            }
        }