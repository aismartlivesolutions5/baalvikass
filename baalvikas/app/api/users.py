"""
Users API Routes - Role-Based Auth
====================================
Login with phone → returns role (worker / cdpo / supervisor)
Frontend routes accordingly after receiving role in response.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from loguru import logger
from datetime import datetime

from app.services.supabase import SupabaseService

router = APIRouter()


# ── Request / Response Models ────────────────────────────────────────────────

class LoginRequest(BaseModel):
    phone: str

class LoginResponse(BaseModel):
    success:      bool
    message:      str
    user_id:      Optional[str] = None
    full_name:    Optional[str] = None
    role:         Optional[str] = None   # worker / cdpo / supervisor
    awc_code:     Optional[int] = None   # workers only
    center_name:  Optional[str] = None   # workers only
    district:     Optional[str] = None   # cdpo / supervisor
    mandal:       Optional[str] = None

class WorkerProfile(BaseModel):
    user_id:              str
    full_name:            str
    phone:                str
    role:                 str
    awc_code:             Optional[int]
    center_name:          Optional[str]
    district:             Optional[str]
    total_screenings:     int = 0
    screenings_this_month:int = 0
    pending_followups:    int = 0
    high_risk_count:      int = 0


# ── Helpers ──────────────────────────────────────────────────────────────────

def _normalize_phone(phone: str) -> str:
    """Normalize phone to +91XXXXXXXXXX format."""
    phone = phone.strip().replace(" ", "").replace("-", "")
    if phone.startswith("0"):
        phone = "+91" + phone[1:]
    elif phone.startswith("91") and len(phone) == 12:
        phone = "+" + phone
    elif not phone.startswith("+"):
        phone = "+91" + phone
    return phone


# ── Health ───────────────────────────────────────────────────────────────────

@router.get("/health")
async def health():
    return {"status": "healthy", "service": "users"}


# ── Login ────────────────────────────────────────────────────────────────────

@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest):
    """
    Phone-based login.
    Returns role so frontend can route:
      worker     → /dashboard  (mobile screening view)
      cdpo       → /cdpo       (district analytics)
      supervisor → /cdpo       (full state view)
    """
    try:
        phone = _normalize_phone(req.phone)
        logger.info(f"Login attempt: {phone}")

        db = SupabaseService.get_client()

        # Look up user by phone
        result = db.table("users").select(
            "id, phone, full_name, role, awc_code, district, mandal, is_active"
        ).eq("phone", phone).execute()

        if not result.data:
            # Demo fallback — useful during hackathon judging
            logger.warning(f"Phone {phone} not found, returning demo worker")
            return LoginResponse(
                success=True,
                message="Login successful (Demo Mode)",
                user_id=f"demo-{phone[-4:]}",
                full_name="Demo Worker",
                role="worker",
                awc_code=1001,
                center_name="Anganwadi Center 1001",
                district="Chittoor",
            )

        user = result.data[0]

        if not user.get("is_active", True):
            raise HTTPException(status_code=403, detail="Account is inactive")

        # Update last_login
        try:
            db.table("users").update(
                {"last_login": datetime.utcnow().isoformat()}
            ).eq("id", user["id"]).execute()
        except Exception:
            pass  # Non-critical

        # Fetch center name for workers
        center_name = None
        if user.get("awc_code"):
            try:
                c = db.table("awc_centers").select("center_name").eq(
                    "awc_code", user["awc_code"]
                ).execute()
                if c.data:
                    center_name = c.data[0].get("center_name")
            except Exception:
                pass

        logger.info(f"Login success: {user['full_name']} role={user['role']}")

        return LoginResponse(
            success=True,
            message="Login successful",
            user_id=user["id"],
            full_name=user["full_name"],
            role=user["role"],
            awc_code=user.get("awc_code"),
            center_name=center_name,
            district=user.get("district"),
            mandal=user.get("mandal"),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error: {e}")
        raise HTTPException(status_code=500, detail=f"Login failed: {str(e)}")


# ── Logout ───────────────────────────────────────────────────────────────────

@router.post("/logout")
async def logout():
    return {"success": True, "message": "Logged out successfully"}


# ── Get Profile ──────────────────────────────────────────────────────────────

@router.get("/profile")
async def get_profile(user_id: str):
    """
    Full profile with stats.
    Works for all roles — stats differ by role.
    """
    try:
        db = SupabaseService.get_client()

        user_res = db.table("users").select(
            "id, phone, full_name, role, awc_code, district, mandal"
        ).eq("id", user_id).execute()

        if not user_res.data:
            raise HTTPException(status_code=404, detail="User not found")

        user = user_res.data[0]
        role = user["role"]

        # Center name
        center_name = None
        if user.get("awc_code"):
            try:
                c = db.table("awc_centers").select("center_name").eq(
                    "awc_code", user["awc_code"]
                ).execute()
                if c.data:
                    center_name = c.data[0].get("center_name")
            except Exception:
                pass

        # Stats for workers
        total_screenings      = 0
        screenings_this_month = 0
        pending_followups     = 0
        high_risk_count       = 0

        if role == "worker":
            try:
                sess = db.table("screening_sessions").select(
                    "id, screened_at, final_category, followup_required, followup_completed"
                ).eq("worker_id", user_id).execute()

                sessions = sess.data or []
                total_screenings = len(sessions)
                now_month = datetime.utcnow().month
                now_year  = datetime.utcnow().year

                for s in sessions:
                    try:
                        dt = datetime.fromisoformat(
                            s["screened_at"].replace("Z", "+00:00")
                        )
                        if dt.month == now_month and dt.year == now_year:
                            screenings_this_month += 1
                    except Exception:
                        pass
                    if s.get("final_category") == "HIGH_RISK":
                        high_risk_count += 1
                    if s.get("followup_required") and not s.get("followup_completed"):
                        pending_followups += 1

            except Exception as e:
                logger.warning(f"Could not fetch worker stats: {e}")

        return {
            "user_id":              user["id"],
            "full_name":            user["full_name"],
            "phone":                user["phone"],
            "role":                 role,
            "awc_code":             user.get("awc_code"),
            "center_name":          center_name,
            "district":             user.get("district"),
            "mandal":               user.get("mandal"),
            "total_screenings":     total_screenings,
            "screenings_this_month":screenings_this_month,
            "pending_followups":    pending_followups,
            "high_risk_count":      high_risk_count,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Profile error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── List Users (supervisor only) ─────────────────────────────────────────────

@router.get("/workers")
async def list_workers(district: Optional[str] = None, awc_code: Optional[int] = None):
    """List workers, optionally filtered by district or AWC center."""
    try:
        db = SupabaseService.get_client()
        query = db.table("users").select(
            "id, full_name, phone, role, awc_code, district, mandal, is_active, last_login"
        ).eq("role", "worker")

        if district:
            query = query.eq("district", district)
        if awc_code:
            query = query.eq("awc_code", awc_code)

        result = query.execute()
        return {"workers": result.data or []}

    except Exception as e:
        logger.error(f"List workers error: {e}")
        raise HTTPException(status_code=500, detail=str(e))