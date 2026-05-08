"""
Infant Assessment API Routes
=============================
Handles structured behavioral observation assessments for children 0–18 months.
These children cannot do video-based prompt-response screenings, so workers
fill in a validated observation checklist during direct interaction.

Covers: Problem A gap for 0–18 month age group.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
import uuid
from loguru import logger

# Import from your project structure
import sys
sys.path.insert(0, '/mnt/project')

from app.services.supabase import SupabaseService

# Import the new risk engine (place risk_engine.py in app/services/)
from app.services.risk_engine import (
    RiskEngineInput, compute_risk, build_input_from_ecd_records
)
from app.services.gemini_service import GeminiService

router = APIRouter()


def is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def is_missing_identifier(value: Optional[str]) -> bool:
    if value is None:
        return True
    normalized = str(value).strip().lower()
    return normalized in {"", "null", "undefined", "none"}


# ── Request models ───────────────────────────────────────────────────────────

class InfantObservation(BaseModel):
    """
    Behavioral observation checklist for 0–18 months.
    All scores are 0.0–1.0 (worker assigns based on observed behavior).
    None = not observed / not applicable for this age.
    """
    # Social & Emotional
    social_smile_response:    Optional[float] = Field(None, ge=0.0, le=1.0,
        description="Does baby smile back when smiled at? 0=No, 0.5=Partial, 1.0=Yes clearly")
    eye_contact_quality:      Optional[float] = Field(None, ge=0.0, le=1.0,
        description="Does baby make eye contact? 0=Avoids, 0.5=Inconsistent, 1.0=Good")

    # Visual & Tracking
    visual_tracking_response: Optional[float] = Field(None, ge=0.0, le=1.0,
        description="Does baby follow a moving object with eyes? 0=No, 0.5=Partial, 1.0=Yes")

    # Auditory / Hearing
    sound_response:           Optional[float] = Field(None, ge=0.0, le=1.0,
        description="Does baby respond to sounds/voice? 0=No response, 1.0=Responds clearly")
    startles_to_loud_sound:   Optional[bool]  = Field(None,
        description="Does baby startle at loud unexpected sounds?")

    # Motor Milestones (worker observes or tests)
    motor_milestone_score:    Optional[float] = Field(None, ge=0.0, le=1.0,
        description="Age-appropriate motor milestones met (0=none, 0.5=partial, 1.0=all)")

    # Vocalization
    vocalization_score:       Optional[float] = Field(None, ge=0.0, le=1.0,
        description="Cooing, babbling, or words as expected for age (0=none, 1.0=age-appropriate)")

    # Feeding
    feeding_concerns:         bool = False
    feeding_notes:            Optional[str] = None


class InfantAssessmentRequest(BaseModel):
    child_id:    str
    worker_id:   str
    age_months:  int = Field(..., ge=0, le=18)
    observation: InfantObservation
    capture_lat: float
    capture_lng: float

    # Optional: structured data if child is in ECD dataset
    ecd_child_id: Optional[str] = None   # e.g., "AP_ECD_000001"

    # Worker notes in Telugu/English
    worker_notes: Optional[str] = None


class DomainScore(BaseModel):
    domain: str
    score: float
    status: str  # Good / Borderline / Concern


class InfantAssessmentResponse(BaseModel):
    session_id:        str
    final_category:    str
    composite_score:   int
    confidence:        str
    assessment_method: str
    delayed_domains:   List[str]
    domain_breakdown:  List[DomainScore]
    top_reasons:       List[str]
    risk_summary:      str
    needs_referral:    bool
    needs_nutrition_support: bool
    recommendations_worker_te:  str
    recommendations_parent_te:  str
    recommendations_doctor_te:  Optional[str]
    age_appropriate_milestones: List[str]


# ── Age-appropriate milestone descriptions ───────────────────────────────────

MILESTONES_BY_AGE = {
    (0, 3): [
        "Smiles in response to faces",
        "Follows moving objects with eyes",
        "Startles to loud sounds",
        "Makes cooing sounds",
        "Lifts head briefly when on tummy",
    ],
    (4, 6): [
        "Laughs and squeals",
        "Reaches for objects",
        "Rolls from tummy to back",
        "Recognizes familiar faces",
        "Babbles with consonant sounds",
    ],
    (7, 9): [
        "Sits with/without support",
        "Responds to own name",
        "Uses pincer grasp (thumb + finger)",
        "Transfers objects hand to hand",
        "Shows stranger anxiety",
    ],
    (10, 12): [
        "Pulls to stand",
        "Says mama/dada",
        "Waves bye-bye",
        "Points to objects",
        "Understands simple instructions",
    ],
    (13, 18): [
        "Walks independently",
        "Uses 5–10 words",
        "Stacks 2–3 blocks",
        "Follows 2-step commands",
        "Shows pretend play (feeds doll)",
    ],
}


def get_milestones_for_age(age_months: int) -> List[str]:
    for (min_age, max_age), milestones in MILESTONES_BY_AGE.items():
        if min_age <= age_months <= max_age:
            return milestones
    return MILESTONES_BY_AGE[(13, 18)]


# ── Main endpoint ────────────────────────────────────────────────────────────

@router.post("/infant-assess", response_model=InfantAssessmentResponse)
async def assess_infant(req: InfantAssessmentRequest):
    """
    Structured behavioral observation assessment for children 0–18 months.
    Accepts a checklist from the Anganwadi worker and returns risk classification.
    """
    try:
        obs = req.observation
        db = SupabaseService.get_client()

        if is_missing_identifier(req.child_id):
            raise HTTPException(
                status_code=400,
                detail="Missing child_id. Please select/register a child before assessment.",
            )
        if is_missing_identifier(req.worker_id):
            raise HTTPException(
                status_code=400,
                detail="Missing worker_id. Please login again.",
            )

        # Resolve child UUID (accepts student_id or UUID)
        if is_uuid(req.child_id):
            child_record = SupabaseService.get_child_by_id(req.child_id)
            if not child_record:
                raise HTTPException(status_code=404, detail=f"Child not found with id: {req.child_id}")
            child_uuid = req.child_id
        else:
            child_record = SupabaseService.get_child_by_student_id(req.child_id)
            if not child_record:
                raise HTTPException(status_code=404, detail=f"Child not found with student_id: {req.child_id}")
            child_uuid = child_record["id"]

        # Worker should be UUID from auth session; enforce early so inserts don't silently fail.
        if not is_uuid(req.worker_id):
            raise HTTPException(
                status_code=400,
                detail="Invalid worker_id. Please login again and retry.",
            )
        worker_uuid = req.worker_id

        # ── Build risk engine input ────────────────────────────────
        inp = RiskEngineInput(age_months=req.age_months)

        # Map observations to infant checklist fields
        inp.social_smile_response    = obs.social_smile_response
        inp.visual_tracking_response = obs.visual_tracking_response
        inp.sound_response           = obs.sound_response
        inp.motor_milestone_score    = obs.motor_milestone_score
        inp.vocalization_score       = obs.vocalization_score

        # If startles_to_loud_sound is False and age < 6m, that's a concern
        if obs.startles_to_loud_sound is False and req.age_months <= 6:
            inp.sound_response = min(inp.sound_response or 0.5, 0.2)

        # If feeding concerns + young infant, affects nutrition flag
        if obs.feeding_concerns:
            inp.nutrition_risk = "Moderate"

        # Optionally enrich with ECD structured data if child in dataset
        if req.ecd_child_id:
            def fetch(table: str):
                try:
                    r = db.table(table).select("*").eq("child_id", req.ecd_child_id).execute()
                    return r.data[0] if r.data else {}
                except Exception:
                    return {}

            dev_risk  = fetch("ecd_developmental_risk")
            da        = fetch("ecd_developmental_assessment")
            neuro     = fetch("ecd_neuro_behavioral")
            nutrition = fetch("ecd_nutrition")
            env       = fetch("ecd_environment")

            # Merge structured data into input
            enriched = build_input_from_ecd_records(
                req.age_months, dev_risk, da, neuro, nutrition, env
            )
            # Keep infant observations, add structured data
            enriched.social_smile_response    = inp.social_smile_response
            enriched.visual_tracking_response = inp.visual_tracking_response
            enriched.sound_response           = inp.sound_response
            enriched.motor_milestone_score    = inp.motor_milestone_score
            enriched.vocalization_score       = inp.vocalization_score
            inp = enriched

        # ── Compute risk ───────────────────────────────────────────
        result = compute_risk(inp)

        # ── Domain breakdown for display ───────────────────────────
        domain_scores_list = []
        obs_map = {
            "Social Response":   obs.social_smile_response,
            "Visual Tracking":   obs.visual_tracking_response,
            "Hearing Response":  obs.sound_response,
            "Motor Milestones":  obs.motor_milestone_score,
            "Vocalization":      obs.vocalization_score,
        }
        for domain, score in obs_map.items():
            if score is not None:
                status = (
                    "Concern" if score < 0.4 else
                    "Borderline" if score < 0.65 else
                    "Good"
                )
                domain_scores_list.append(DomainScore(
                    domain=domain, score=round(score * 100, 0), status=status
                ))

        # ── Generate Telugu recommendations ────────────────────────
        rec_worker = GeminiService.generate_worker_recommendations(
            category=result.final_category,
            reasons=result.top_reasons,
            speech_score=obs.vocalization_score or 0.5,
            attention_score=obs.visual_tracking_response or 0.5,
            hearing_score=obs.sound_response or 0.5,
            age_months=req.age_months,
        )
        rec_parent = GeminiService.generate_parent_recommendations(
            category=result.final_category,
            reasons=result.top_reasons,
            age_months=req.age_months,
        )
        rec_doctor = None
        if result.needs_immediate_referral:
            rec_doctor = GeminiService.generate_doctor_recommendations(
                category=result.final_category,
                reasons=result.top_reasons,
                age_months=req.age_months,
            )

        # ── Store in Supabase ──────────────────────────────────────
        speech_score = obs.vocalization_score or 0.0
        attention_score = obs.visual_tracking_response or 0.0
        hearing_score = obs.sound_response or 0.0
        expression_score = obs.social_smile_response or 0.0

        stored = SupabaseService.store_screening_session(
            child_id=child_uuid,
            worker_id=worker_uuid,
            age_months=req.age_months,
            speech_score=speech_score,
            attention_score=attention_score,
            hearing_score=hearing_score,
            expression_score=expression_score,
            final_category=result.final_category,
            top_reasons=result.top_reasons,
            output_summary=result.risk_summary,
            recommendations_worker_te=rec_worker,
            recommendations_parent_te=rec_parent,
            recommendations_doctor_te=rec_doctor or "",
            prediction_method="INFANT_CHECKLIST",
            capture_lat=req.capture_lat,
            capture_lng=req.capture_lng,
            cues=[],
        )

        session_id = stored.get("id")
        if not session_id:
            raise HTTPException(status_code=500, detail="Failed to store infant assessment session")

        screened_at = stored.get("screened_at") or datetime.utcnow().isoformat()
        overall_score = round(
            (
                speech_score * 0.35
                + attention_score * 0.30
                + hearing_score * 0.20
                + expression_score * 0.15
            ) * 100
        )
        SupabaseService.update_child_last_screening(
            child_id=child_uuid,
            screened_at=screened_at,
            final_category=result.final_category,
            overall_score=overall_score,
        )

        return InfantAssessmentResponse(
            session_id=session_id,
            final_category=result.final_category,
            composite_score=result.composite_score,
            confidence=result.confidence,
            assessment_method=result.assessment_method,
            delayed_domains=result.delayed_domains,
            domain_breakdown=domain_scores_list,
            top_reasons=result.top_reasons,
            risk_summary=result.risk_summary,
            needs_referral=result.needs_immediate_referral,
            needs_nutrition_support=result.needs_nutrition_intervention,
            recommendations_worker_te=rec_worker,
            recommendations_parent_te=rec_parent,
            recommendations_doctor_te=rec_doctor,
            age_appropriate_milestones=get_milestones_for_age(req.age_months),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Infant assessment error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── Health ───────────────────────────────────────────────────────────────────
@router.get("/health")
async def health():
    return {"status": "healthy", "service": "infant-assessment"}
