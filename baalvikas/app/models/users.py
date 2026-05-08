from pydantic import BaseModel, Field, validator
from typing import Optional
from datetime import datetime


class UserLogin(BaseModel):
    """
    User login request model - PHONE BASED
    """
    phone: str = Field(..., description="User phone number (10 digits)")
    
    @validator('phone')
    def validate_phone(cls, v):
        if not v or len(v) != 10 or not v.isdigit():
            raise ValueError("Phone must be 10 digits")
        return v
    
    class Config:
        schema_extra = {
            "example": {
                "phone": "9876543210"
            }
        }


class UserLoginResponse(BaseModel):
    """
    Response after successful login.
    """
    success: bool = Field(..., description="Login success status")
    message: str = Field(..., description="Response message")
    worker_id: Optional[str] = Field(None, description="Worker's unique identifier")
    worker_name: Optional[str] = Field(None, description="Worker's full name")
    center_id: Optional[str] = Field(None, description="Assigned center ID")
    center_name: Optional[str] = Field(None, description="Center name")
    
    class Config:
        schema_extra = {
            "example": {
                "success": True,
                "message": "Login successful",
                "worker_id": "WORKER_001",
                "worker_name": "Lakshmi Devi",
                "center_id": "CENTER_001",
                "center_name": "AWC Vijayawada - 12"
            }
        }


class User(BaseModel):
    """
    User information model.
    """
    user_id: str = Field(..., description="User's unique identifier")
    phone: str = Field(..., description="User phone number")
    name: str = Field(..., description="User's full name")
    role: str = Field(..., description="User role: worker or admin")
    center_id: Optional[str] = Field(None, description="Assigned center ID (for workers)")
    is_active: bool = Field(default=True, description="Whether user account is active")
    created_at: Optional[datetime] = Field(None, description="Account creation timestamp")
    
    @validator('role')
    def validate_role(cls, v):
        allowed_roles = ['worker', 'admin']
        if v not in allowed_roles:
            raise ValueError(f"Role must be one of: {', '.join(allowed_roles)}")
        return v
    
    class Config:
        orm_mode = True
        schema_extra = {
            "example": {
                "user_id": "USER_001",
                "phone": "9876543210",
                "name": "Lakshmi Devi",
                "role": "worker",
                "center_id": "CENTER_001",
                "is_active": True,
                "created_at": "2025-01-01T00:00:00"
            }
        }


class WorkerProfile(User):
    """
    Extended worker profile with statistics.
    """
    total_screenings: int = Field(default=0, description="Total screenings conducted")
    screenings_this_month: int = Field(default=0, description="Screenings this month")
    pending_followups: int = Field(default=0, description="Number of pending follow-ups")
    
    class Config:
        schema_extra = {
            "example": {
                "user_id": "USER_001",
                "phone": "9876543210",
                "name": "Lakshmi Devi",
                "role": "worker",
                "center_id": "CENTER_001",
                "is_active": True,
                "total_screenings": 45,
                "screenings_this_month": 12,
                "pending_followups": 3
            }
        }