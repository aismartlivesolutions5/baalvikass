from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from pydantic import BaseModel
from loguru import logger
import uuid as uuid_lib

from app.services.supabase import SupabaseService

router = APIRouter()


# ── Models ────────────────────────────────────────────────────────────────────

class FollowUp(BaseModel):
    session_id:        str
    child_id:          str
    child_name:        str
    age_months:        int
    screened_at:       str
    final_category:    str
    top_reasons:       List[str] = []
    followup_required: bool
    followup_completed:bool
    followup_date:     Optional[str] = None
    followup_notes:    Optional[str] = None


class FollowUpListResponse(BaseModel):
    followups:       List[FollowUp]
    total_count:     int
    pending_count:   int
    completed_count: int
    awc_code:        Optional[int]


class FollowUpSubmit(BaseModel):
    session_id:         str
    followup_notes:     str
    followup_completed: bool = True


class FollowUpResponse(BaseModel):
    session_id:         str
    followup_completed: bool
    followup_date:      Optional[str]
    message:            str


# ── Helpers ───────────────────────────────────────────────────────────────────

def is_uuid(value: str) -> bool:
    try:
        uuid_lib.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/health")
async def health():
    return {"status": "healthy", "service": "followups"}


@router.get("/", response_model=FollowUpListResponse)
async def get_followups(
    awc_code:  Optional[int] = Query(None, description="AWC center code"),
    center_id: Optional[str] = Query(None, description="Deprecated — use awc_code"),
):
    """
    Get follow-ups for an AWC center.
    Accepts awc_code (int) as primary param.
    center_id kept for backward compat.
    """
    try:
        # Resolve awc_code
        resolved: Optional[int] = awc_code
        if resolved is None and center_id:
            try:
                resolved = int(center_id)
            except ValueError:
                pass

        if not resolved:
            return FollowUpListResponse(
                followups=[], total_count=0,
                pending_count=0, completed_count=0, awc_code=None
            )

        followup_data = SupabaseService.get_followups_by_center(resolved)

        followups = []
        pending = 0
        completed = 0

        for record in followup_data:
            child_info = record.get("children", {})
            fu = FollowUp(
                session_id=        record.get("id"),
                child_id=          record.get("child_id"),
                child_name=        child_info.get("full_name", "Unknown"),
                age_months=        child_info.get("age_months", 0),
                screened_at=       record.get("screened_at"),
                final_category=    record.get("final_category"),
                top_reasons=       record.get("top_reasons", []),
                followup_required= record.get("followup_required", True),
                followup_completed=record.get("followup_completed", False),
                followup_date=     record.get("followup_completed_at"),
                followup_notes=    record.get("followup_notes"),
            )
            followups.append(fu)
            if fu.followup_completed:
                completed += 1
            else:
                pending += 1

        return FollowUpListResponse(
            followups=followups,
            total_count=len(followups),
            pending_count=pending,
            completed_count=completed,
            awc_code=resolved,
        )

    except Exception as e:
        logger.error(f"Error fetching followups: {e}")
        return FollowUpListResponse(
            followups=[], total_count=0,
            pending_count=0, completed_count=0, awc_code=awc_code
        )


@router.get("/pending", response_model=FollowUpListResponse)
async def get_pending_followups(
    awc_code:  Optional[int] = Query(None),
    center_id: Optional[str] = Query(None),
):
    all_resp = await get_followups(awc_code=awc_code, center_id=center_id)
    pending = [f for f in all_resp.followups if not f.followup_completed]
    return FollowUpListResponse(
        followups=pending,
        total_count=len(pending),
        pending_count=len(pending),
        completed_count=0,
        awc_code=all_resp.awc_code,
    )


@router.post("/submit", response_model=FollowUpResponse)
async def submit_followup(request: FollowUpSubmit):
    try:
        updated = SupabaseService.update_followup_status(
            session_id=         request.session_id,
            followup_notes=     request.followup_notes,
            followup_completed= request.followup_completed,
        )
        if not updated:
            raise HTTPException(status_code=404, detail=f"Session not found: {request.session_id}")

        return FollowUpResponse(
            session_id=         request.session_id,
            followup_completed= request.followup_completed,
            followup_date=      updated.get("followup_completed_at"),
            message=            "Follow-up submitted successfully",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error submitting followup: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{session_id}")
async def get_followup_details(session_id: str):
    try:
        client = SupabaseService.get_client()
        response = (
            client.table("screening_sessions")
            .select("*, children(*)")
            .eq("id", session_id)
            .execute()
        )
        if not response.data:
            raise HTTPException(status_code=404, detail=f"Session not found: {session_id}")
        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching followup details: {e}")
        raise HTTPException(status_code=500, detail=str(e))