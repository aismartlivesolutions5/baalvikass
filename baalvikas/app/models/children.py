from pydantic import BaseModel, Field, validator
from typing import Optional
from datetime import datetime


class ChildCreate(BaseModel):
    """
    Model for creating a new child registration.
    Used when registering a child before screening.
    """
    full_name: str = Field(..., description="Child's full name", min_length=2, max_length=100)
    age_months: int = Field(..., description="Child's age in months", ge=36, le=72)
    gender: str = Field(..., description="Child's gender: M or F")
    parent_name: str = Field(..., description="Parent/guardian name", min_length=2, max_length=100)
    parent_phone: str = Field(..., description="Parent/guardian phone number", min_length=10, max_length=15)
    address: str = Field(..., description="Home address", min_length=5, max_length=500)
    center_id: str = Field(..., description="Anganwadi center ID")
    
    @validator('gender')
    def validate_gender(cls, v):
        if v not in ['M', 'F']:
            raise ValueError("Gender must be 'M' or 'F'")
        return v
    
    @validator('parent_phone')
    def validate_phone(cls, v):
        # Remove any spaces or special characters
        cleaned = ''.join(filter(str.isdigit, v))
        if len(cleaned) != 10:
            raise ValueError("Phone number must be exactly 10 digits")
        return cleaned
    
    class Config:
        schema_extra = {
            "example": {
                "full_name": "రామ్",
                "age_months": 48,
                "gender": "M",
                "parent_name": "లక్ష్మి",
                "parent_phone": "9876543210",
                "address": "Village, District",
                "center_id": "CENTER_001"
            }
        }


class ChildCreatedResponse(BaseModel):
    """
    Response after successfully creating a child.
    """
    id: str = Field(..., description="Child's UUID")
    student_id: str = Field(..., description="Child's human-readable ID (e.g., CHILD_001)")
    full_name: str
    age_months: int
    gender: str
    center_id: str
    created_at: str
    message: str = "Child registered successfully"
    
    class Config:
        schema_extra = {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "student_id": "CHILD_001",
                "full_name": "రామ్",
                "age_months": 48,
                "gender": "M",
                "center_id": "CENTER_001",
                "created_at": "2025-02-02T10:30:00",
                "message": "Child registered successfully"
            }
        }


class Child(BaseModel):
    """
    Child information model.
    Represents a child registered at an Anganwadi center.
    """
    student_id: str = Field(..., description="Child's unique identifier")
    student_name: str = Field(..., description="Child's name")
    age_months: int = Field(..., description="Child's age in months", ge=0, le=72)
    gender: str = Field(..., description="Child's gender: M or F")
    center_id: str = Field(..., description="Anganwadi center ID")
    parent_name: Optional[str] = Field(None, description="Parent/guardian name")
    parent_contact: Optional[str] = Field(None, description="Parent/guardian contact number")
    last_screening_date: Optional[str] = Field(None, description="Last screening date (ISO)")
    last_risk_level: Optional[str] = Field(None, description="Last risk category")
    last_score: Optional[float] = Field(None, description="Last overall score (0-100)")
    
    @validator('gender')
    def validate_gender(cls, v):
        if v not in ['M', 'F']:
            raise ValueError("Gender must be 'M' or 'F'")
        return v
    
    class Config:
        orm_mode = True
        schema_extra = {
            "example": {
                "student_id": "CHILD_001",
                "student_name": "రామ్",
                "age_months": 48,
                "gender": "M",
                "center_id": "CENTER_001",
                "parent_name": "లక్ష్మి",
                "parent_contact": "9876543210",
                "last_screening_date": "2025-01-15T10:30:00",
                "last_risk_level": "LOW_RISK",
                "last_score": 78
            }
        }


class ChildListResponse(BaseModel):
    """
    Response model for listing children in a center.
    """
    children: list[Child] = Field(..., description="List of children")
    total_count: int = Field(..., description="Total number of children")
    center_id: str = Field(..., description="Center ID")
    
    class Config:
        schema_extra = {
            "example": {
                "children": [
                    {
                        "student_id": "CHILD_001",
                        "student_name": "రామ్",
                        "age_months": 48,
                        "gender": "M",
                        "center_id": "CENTER_001"
                    }
                ],
                "total_count": 1,
                "center_id": "CENTER_001"
            }
        }


class ChildDetailResponse(Child):
    """
    Detailed child information including screening history.
    """
    last_screened_at: Optional[datetime] = Field(None, description="Last screening date")
    total_screenings: int = Field(default=0, description="Total number of screenings")
    latest_category: Optional[str] = Field(None, description="Most recent screening category")
    followup_required: bool = Field(default=False, description="Whether follow-up is needed")
    
    class Config:
        schema_extra = {
            "example": {
                "student_id": "CHILD_001",
                "student_name": "రామ్",
                "age_months": 48,
                "gender": "M",
                "center_id": "CENTER_001",
                "last_screened_at": "2025-01-15T10:30:00",
                "total_screenings": 3,
                "latest_category": "LOW_RISK",
                "followup_required": False
            }
        }
