from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from pydantic import BaseModel
from loguru import logger
import uuid as uuid_lib
from datetime import datetime

from app.services.supabase import SupabaseService

router = APIRouter()


# ── Models ────────────────────────────────────────────────────────────────────

class ChildCreate(BaseModel):
    full_name:    str
    age_months:   int
    gender:       str          # M / F
    parent_name:  Optional[str] = None
    parent_phone: Optional[str] = None
    address:      Optional[str] = None
    awc_code:     Optional[int] = None
    center_id:    Optional[str] = None   # Backward-compat: old frontend key


class ChildCreatedResponse(BaseModel):
    id:          str
    student_id:  str
    full_name:   str
    age_months:  int
    gender:      str
    awc_code:    int
    created_at:  str
    message:     str


class Child(BaseModel):
    id:                  str
    student_id:          Optional[str]
    full_name:           str
    age_months:          int
    gender:              str
    awc_code:            Optional[int]
    mandal:              Optional[str]
    district:            Optional[str]
    parent_name:         Optional[str]
    parent_phone:        Optional[str]
    address:             Optional[str]
    ecd_child_id:        Optional[str]
    last_screening_date: Optional[str] = None
    last_risk_level:     Optional[str] = None
    last_score:          Optional[int] = None

    class Config:
        extra = "allow"


class ChildListResponse(BaseModel):
    children:    List[Child]
    total_count: int
    awc_code:    Optional[int]


class ChildDetailResponse(BaseModel):
    id:               str
    student_id:       Optional[str]
    full_name:        str
    age_months:       int
    gender:           str
    awc_code:         Optional[int]
    mandal:           Optional[str]
    district:         Optional[str]
    parent_name:      Optional[str]
    parent_contact:   Optional[str]
    ecd_child_id:     Optional[str]
    total_screenings: int
    latest_category:  Optional[str]
    last_screened_at: Optional[str]
    followup_required:bool


# ── Helpers ───────────────────────────────────────────────────────────────────

def is_uuid(value: str) -> bool:
    try:
        uuid_lib.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


def generate_student_id(awc_code: int) -> str:
    try:
        existing = SupabaseService.get_children_by_center(awc_code)
        return f"CHILD_{len(existing) + 1:03d}"
    except Exception:
        import time
        return f"CHILD_{int(time.time()) % 10000:04d}"


def resolve_awc_code(payload: ChildCreate) -> int:
    """
    Accept both new awc_code (int) and legacy center_id (stringified int).
    """
    if payload.awc_code is not None:
        return payload.awc_code

    if payload.center_id:
        try:
            return int(payload.center_id)
        except ValueError:
            pass

    raise HTTPException(
        status_code=422,
        detail="Missing/invalid center identifier. Provide awc_code (int) or center_id (numeric string).",
    )


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/health")
async def health():
    return {"status": "healthy", "service": "children"}


@router.post("/", response_model=ChildCreatedResponse, status_code=201)
async def create_child(child_data: ChildCreate):
    try:
        resolved_awc = resolve_awc_code(child_data)
        gender = (child_data.gender or "").strip().upper()
        if gender not in {"M", "F"}:
            raise HTTPException(status_code=422, detail="gender must be 'M' or 'F'")

        logger.info(f"Creating child: {child_data.full_name} at AWC: {resolved_awc}")

        student_id = generate_student_id(resolved_awc)

        # Duplicate check
        db = SupabaseService.get_client()
        existing = (
            db.table("children")
            .select("id")
            .eq("awc_code", resolved_awc)
            .eq("full_name", child_data.full_name)
            .eq("parent_phone", child_data.parent_phone or "")
            .execute()
        )
        if existing.data:
            raise HTTPException(
                status_code=409,
                detail="A child with this name and parent phone already exists in this center."
            )

        # Fetch center info for mandal/district
        center_res = db.table("awc_centers").select("mandal, district").eq(
            "awc_code", resolved_awc
        ).execute()
        center = center_res.data[0] if center_res.data else {}

        record = {
            "student_id":  student_id,
            "full_name":   child_data.full_name,
            "age_months":  child_data.age_months,
            "gender":      gender,
            "parent_name": child_data.parent_name,
            "parent_phone":child_data.parent_phone,
            "address":     child_data.address,
            "awc_code":    resolved_awc,
            "mandal":      center.get("mandal"),
            "district":    center.get("district"),
            "is_active":   True,
            "created_at":  datetime.utcnow().isoformat(),
        }

        result = db.table("children").insert(record).execute()

        if not result.data:
            raise HTTPException(status_code=500, detail="Failed to create child record")

        created = result.data[0]
        logger.info(f"Child created: {student_id} (UUID: {created['id']})")

        return ChildCreatedResponse(
            id=created["id"],
            student_id=created["student_id"],
            full_name=created["full_name"],
            age_months=created["age_months"],
            gender=created["gender"],
            awc_code=created.get("awc_code", resolved_awc),
            created_at=created["created_at"],
            message="Child registered successfully",
        )

    except HTTPException:
        raise
    except Exception as e:
        error_text = str(e)
        if "violates row-level security policy" in error_text.lower():
            logger.error(f"RLS blocked child creation: {e}")
            raise HTTPException(
                status_code=403,
                detail=(
                    "Database policy blocked child creation. "
                    "Use SUPABASE_SERVICE_KEY in backend or update children insert policy."
                ),
            )
        logger.error(f"Error creating child: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create child: {str(e)}")


@router.get("/", response_model=ChildListResponse)
async def get_children(
    awc_code: Optional[int] = Query(None, description="AWC center code"),
    center_id: Optional[str] = Query(None, description="Deprecated — use awc_code"),
    include_last_screening: bool = Query(False),
):
    """
    List children for an AWC center.
    Accepts awc_code (int) as primary param.
    Also accepts center_id for backward compat — treats it as awc_code if numeric.
    """
    try:
        # Resolve awc_code — support old center_id param if numeric
        resolved_awc: Optional[int] = awc_code
        if resolved_awc is None and center_id:
            try:
                resolved_awc = int(center_id)
            except ValueError:
                pass  # center_id was a UUID in old schema — ignore

        if not resolved_awc:
            logger.info("No valid awc_code provided, returning empty list")
            return ChildListResponse(children=[], total_count=0, awc_code=None)

        if include_last_screening:
            children_data = SupabaseService.get_children_by_center_with_last_screening(resolved_awc)
        else:
            children_data = SupabaseService.get_children_by_center(resolved_awc)

        children = [Child(**c) for c in children_data]
        logger.info(f"Found {len(children)} children for AWC: {resolved_awc}")

        return ChildListResponse(
            children=children,
            total_count=len(children),
            awc_code=resolved_awc,
        )

    except Exception as e:
        logger.error(f"Error fetching children: {e}")
        return ChildListResponse(children=[], total_count=0, awc_code=awc_code)


@router.get("/{child_id}", response_model=ChildDetailResponse)
async def get_child_detail(child_id: str):
    try:
        child_data = (
            SupabaseService.get_child_by_id(child_id)
            if is_uuid(child_id)
            else SupabaseService.get_child_by_student_id(child_id)
        )

        if not child_data:
            raise HTTPException(status_code=404, detail=f"Child not found: {child_id}")

        screenings = SupabaseService.get_screening_results(child_data["id"])

        return ChildDetailResponse(
            id=child_data["id"],
            student_id=child_data.get("student_id"),
            full_name=child_data.get("full_name", ""),
            age_months=child_data["age_months"],
            gender=child_data["gender"],
            awc_code=child_data.get("awc_code"),
            mandal=child_data.get("mandal"),
            district=child_data.get("district"),
            parent_name=child_data.get("parent_name"),
            parent_contact=child_data.get("parent_phone"),
            ecd_child_id=child_data.get("ecd_child_id"),
            total_screenings=len(screenings),
            latest_category=screenings[0].get("final_category") if screenings else None,
            last_screened_at=screenings[0].get("screened_at") if screenings else None,
            followup_required=(
                screenings[0].get("final_category") in ["MEDIUM_RISK", "HIGH_RISK"]
                if screenings else False
            ),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching child {child_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{child_id}/screening-history")
async def get_screening_history(child_id: str):
    try:
        child_data = (
            SupabaseService.get_child_by_id(child_id)
            if is_uuid(child_id)
            else SupabaseService.get_child_by_student_id(child_id)
        )

        if not child_data:
            raise HTTPException(status_code=404, detail=f"Child not found: {child_id}")

        screenings = SupabaseService.get_screening_results(child_data["id"])

        return {
            "child_id":    child_data["id"],
            "student_id":  child_data.get("student_id"),
            "full_name":   child_data.get("full_name"),
            "ecd_child_id":child_data.get("ecd_child_id"),
            "screenings":  screenings,
            "total_count": len(screenings),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching screening history for {child_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
