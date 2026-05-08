"""
Activity Plan API
==================
POST /api/children/{child_id}/activity-plan

Logic:
1. Fetch latest 2 screenings for child
2. Extract domain scores from each
3. If only 1 screening → first-time plan based on weak domains
4. If 2 screenings → compare scores domain by domain
   - Improved → lighter continuation activities
   - No improvement / worsened → escalate with new different activities
5. Generate Telugu activity plan via Groq with specific domain context
"""

from fastapi import APIRouter, HTTPException
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
from loguru import logger

from app.services.supabase import SupabaseService
from app.services.gemini_service import GeminiService

router = APIRouter()


# ── Models ────────────────────────────────────────────────────────────────────

class DomainScore(BaseModel):
    domain: str           # "speech" | "attention" | "hearing" | "expression"
    label_te: str         # Telugu label
    current_score: int    # 0-100
    previous_score: Optional[int] = None
    change: Optional[int] = None       # positive = improved
    status: Optional[str] = None      # "improved" | "no_change" | "declined"

class ScreeningComparison(BaseModel):
    has_previous: bool
    current_date: str
    previous_date: Optional[str] = None
    current_risk: str
    previous_risk: Optional[str] = None
    risk_changed: bool
    risk_improved: bool
    domains: List[DomainScore]
    overall_improved: bool          # True if majority of weak domains improved
    stagnant_domains: List[str]     # domains with no improvement

class ActivityPlanResponse(BaseModel):
    child_id: str
    age_months: int
    risk_level: str
    comparison: ScreeningComparison
    activity_plan_te: str           # Telugu activity plan
    plan_type: str                  # "first_time" | "continuation" | "escalated"
    weak_domains: List[str]         # domains that need work
    escalation_needed: bool         # True if HIGH_RISK + no improvement


# ── Domain helpers ────────────────────────────────────────────────────────────

DOMAIN_LABELS_TE = {
    "speech":     "భాష నైపుణ్యాలు",
    "attention":  "దృష్టి కేంద్రీకరణ",
    "hearing":    "వినికిడి స్పందన",
    "expression": "భావప్రకటన",
}

DOMAIN_THRESHOLD = 65  # below this = weak domain


def extract_domain_scores(session: Dict[str, Any]) -> Dict[str, int]:
    return {
        "speech":     round(float(session.get("speech_language_score") or 0) * 100),
        "attention":  round(float(session.get("attention_engagement_score") or 0) * 100),
        "hearing":    round(float(session.get("hearing_response_score") or 0) * 100),
        "expression": round(float(session.get("expression_engagement_score") or 0) * 100),
    }


def map_risk(category: str) -> str:
    mapping = {
        "LOW_RISK": "low", "MEDIUM_RISK": "medium",
        "HIGH_RISK": "high", "AT_RISK": "medium",
        "HIGH_POTENTIAL": "low",
    }
    return mapping.get(category, category.lower())


def compare_domains(current: Dict[str, int], previous: Dict[str, int]) -> List[DomainScore]:
    result = []
    for domain, label_te in DOMAIN_LABELS_TE.items():
        cur = current.get(domain, 0)
        prev = previous.get(domain, 0)
        change = cur - prev
        if abs(change) <= 3:
            status = "no_change"
        elif change > 3:
            status = "improved"
        else:
            status = "declined"
        result.append(DomainScore(
            domain=domain, label_te=label_te,
            current_score=cur, previous_score=prev,
            change=change, status=status,
        ))
    return result


def get_weak_domains(scores: Dict[str, int]) -> List[str]:
    return [d for d, s in scores.items() if s < DOMAIN_THRESHOLD]


# ── Groq prompt ───────────────────────────────────────────────────────────────

def generate_activity_plan(
    age_months: int,
    risk_level: str,
    weak_domains: List[str],
    top_reasons: List[str],
    plan_type: str,         # "first_time" | "continuation" | "escalated"
    stagnant_domains: List[str],
) -> str:
    GeminiService.configure()

    domain_te = [DOMAIN_LABELS_TE.get(d, d) for d in weak_domains]
    stagnant_te = [DOMAIN_LABELS_TE.get(d, d) for d in stagnant_domains]

    if plan_type == "first_time":
        context = "ఈ పిల్లడికి మొదటి సారి స్క్రీనింగ్ చేశారు."
        instruction = "ఈ పిల్లడి బలహీన రంగాలకు అనుగుణంగా కొత్త కార్యకలాపాలు సూచించండి."
    elif plan_type == "continuation":
        context = "గత స్క్రీనింగ్‌తో పోలిస్తే పిల్లల అభివృద్ధిలో మెరుగుదల కనిపిస్తోంది."
        instruction = "మెరుగుపడిన రంగాలను ప్రోత్సహించే కార్యకలాపాలు సూచించండి."
    else:  # escalated
        context = f"గత స్క్రీనింగ్ తర్వాత ఈ రంగాలలో మెరుగుదల లేదు: {', '.join(stagnant_te)}. మునుపటి కార్యకలాపాలు పని చేయలేదు."
        instruction = "వేరే విధానంతో కొత్త కార్యకలాపాలు సూచించండి — మునుపటి సూచనలను పునరావృతం చేయకండి."

    prompt = f"""మీరు ఆంధ్రప్రదేశ్‌లోని అంగన్‌వాడీ కేంద్రాల్లో బాల్య వికాస నిపుణుడు.

పిల్లల వివరాలు:
- వయసు: {age_months} నెలలు ({age_months // 12} సంవత్సరాలు {age_months % 12} నెలలు)
- ప్రమాద స్థాయి: {risk_level.upper()}
- బలహీన రంగాలు: {', '.join(domain_te) if domain_te else 'లేవు'}
- ముఖ్య సూచనలు: {', '.join(top_reasons) if top_reasons else 'అందుబాటులో లేవు'}

పరిస్థితి: {context}

సూచన: {instruction}

అంగన్‌వాడీ కార్యకర్తకు తెలుగులో 3-4 నిర్దిష్ట కార్యకలాపాలు రాయండి:
1. ప్రతి కార్యకలాపం స్పష్టంగా, ఆచరణీయంగా ఉండాలి
2. పిల్లల వయసుకు తగినట్లు ఉండాలి
3. అంగన్‌వాడీలో లేదా ఇంట్లో చేయగలిగేవి ఉండాలి
4. ప్రతి కార్యకలాపానికి ఎంత సేపు చేయాలో చెప్పండి
5. ONLY తెలుగులో రాయండి — ఇంగ్లీష్ వాడకండి
6. వైద్య నిర్ధారణ భాష వాడకండి"""

    try:
        if not GeminiService._client:
            return _fallback_plan(risk_level, plan_type, domain_te)

        response = GeminiService._client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=512,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.error(f"Activity plan Groq failed: {e}")
        return _fallback_plan(risk_level, plan_type, domain_te)


def _fallback_plan(risk_level: str, plan_type: str, domain_te: List[str]) -> str:
    domains_str = ", ".join(domain_te) if domain_te else "సాధారణ అభివృద్ధి"
    if plan_type == "escalated":
        return (
            f"గత కార్యకలాపాలు {domains_str} రంగాలలో ఫలితం ఇవ్వలేదు. "
            "దయచేసి CDPOని సంప్రదించండి మరియు పిల్లను PHCకి తీసుకెళ్ళండి. "
            "రోజూ 15 నిమిషాలు పేరు పిలవడం, వస్తువులు చూపించడం, కళ్ళతో కళ్ళు చూడడం వంటి కార్యకలాపాలు చేయండి."
        )
    elif risk_level == "high":
        return (
            f"{domains_str} రంగాలలో మెరుగుదల కోసం రోజూ 20 నిమిషాలు పిల్లతో కూర్చుని "
            "చిత్రాలు చూపించండి, పేర్లు చెప్పమని అడగండి. వెంటనే PHCలో వైద్యుడిని కలవండి."
        )
    else:
        return (
            f"{domains_str} రంగాలలో మెరుగుదల కోసం రోజూ 15 నిమిషాలు పిల్లతో ఆటలు ఆడండి, "
            "కథలు చెప్పండి, పేర్లు అడగండి. తర్వాత స్క్రీనింగ్‌లో అభివృద్ధి పరిశీలిస్తాం."
        )


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post("/{child_id}/activity-plan", response_model=ActivityPlanResponse)
async def get_activity_plan(child_id: str):
    """
    Generate domain-specific activity plan for a child.
    Compares with previous screening if available.
    Escalates if no improvement detected.
    """
    try:
        client = SupabaseService.get_client()

        # Accept student_id (e.g. "CHILD_004") OR UUID
        # Frontend sends student_id — look that up first
        child_res = client.table("children").select(
            "id, full_name, age_months, ecd_child_id, student_id"
        ).eq("student_id", child_id).execute()

        if not child_res.data:
            child_res = client.table("children").select(
                "id, full_name, age_months, ecd_child_id, student_id"
            ).eq("id", child_id).execute()

        if not child_res.data:
            raise HTTPException(status_code=404, detail=f"Child not found: {child_id}")

        child      = child_res.data[0]
        child_uuid = child["id"]
        age_months = child.get("age_months", 36)

        # Get last 2 screenings using the real UUID
        sessions = client.table("screening_sessions").select("*").eq(
            "child_id", child_uuid
        ).order("screened_at", desc=True).limit(2).execute().data or []

        if not sessions:
            raise HTTPException(status_code=404, detail="No screenings found for this child")

        latest   = sessions[0]
        previous = sessions[1] if len(sessions) > 1 else None

        # Extract scores
        current_scores  = extract_domain_scores(latest)
        current_risk    = map_risk(latest.get("final_category", "LOW_RISK"))
        current_date    = latest.get("screened_at", "")[:10]
        top_reasons     = latest.get("top_reasons") or []

        # Only generate activity plan for MEDIUM/HIGH risk
        if current_risk == "low":
            # Return minimal response for low risk
            domains = [
                DomainScore(
                    domain=d, label_te=DOMAIN_LABELS_TE[d],
                    current_score=s,
                )
                for d, s in current_scores.items()
            ]
            comparison = ScreeningComparison(
                has_previous=previous is not None,
                current_date=current_date,
                previous_date=previous["screened_at"][:10] if previous else None,
                current_risk=current_risk,
                previous_risk=map_risk(previous["final_category"]) if previous else None,
                risk_changed=False, risk_improved=False,
                domains=domains,
                overall_improved=False, stagnant_domains=[],
            )
            return ActivityPlanResponse(
                child_id=child_id, age_months=age_months,
                risk_level=current_risk, comparison=comparison,
                activity_plan_te="పిల్లడి అభివృద్ధి సాధారణంగా ఉంది. ప్రస్తుత కార్యకలాపాలు కొనసాగించండి.",
                plan_type="first_time", weak_domains=[], escalation_needed=False,
            )

        weak_domains = get_weak_domains(current_scores)

        # Build comparison
        if previous:
            prev_scores  = extract_domain_scores(previous)
            prev_risk    = map_risk(previous.get("final_category", "LOW_RISK"))
            prev_date    = previous.get("screened_at", "")[:10]
            domain_list  = compare_domains(current_scores, prev_scores)

            risk_levels = {"low": 0, "medium": 1, "high": 2}
            risk_improved  = risk_levels.get(current_risk, 1) < risk_levels.get(prev_risk, 1)
            risk_worsened  = risk_levels.get(current_risk, 1) > risk_levels.get(prev_risk, 1)

            # Overall improvement: risk must NOT have worsened AND
            # majority of previously weak domains must have improved
            prev_weak = get_weak_domains(prev_scores)
            if risk_worsened:
                # Risk got worse (e.g. Medium -> High) = definitely not improved
                overall_improved = False
            elif prev_weak:
                improved_count = sum(
                    1 for d in domain_list
                    if d.domain in prev_weak and d.status == "improved"
                )
                overall_improved = (not risk_worsened) and (improved_count > len(prev_weak) / 2)
            else:
                overall_improved = not risk_worsened

            # Stagnant = weak domains that didn't improve, OR all domains if risk worsened
            if risk_worsened:
                stagnant = list(DOMAIN_LABELS_TE.keys())  # treat all as stagnant
            else:
                stagnant = [
                    d.domain for d in domain_list
                    if d.domain in prev_weak and d.status in ("no_change", "declined")
                ]

            comparison = ScreeningComparison(
                has_previous=True,
                current_date=current_date, previous_date=prev_date,
                current_risk=current_risk, previous_risk=prev_risk,
                risk_changed=current_risk != prev_risk,
                risk_improved=risk_improved,
                domains=domain_list,
                overall_improved=overall_improved,
                stagnant_domains=stagnant,
            )

            # Determine plan type
            # Escalate if: risk worsened OR no improvement in weak domains
            if risk_worsened or (not overall_improved and len(stagnant) > 0):
                plan_type = "escalated"
            else:
                plan_type = "continuation"

        else:
            # First screening
            domain_list = [
                DomainScore(
                    domain=d, label_te=DOMAIN_LABELS_TE[d],
                    current_score=s,
                )
                for d, s in current_scores.items()
            ]
            comparison = ScreeningComparison(
                has_previous=False,
                current_date=current_date,
                current_risk=current_risk,
                risk_changed=False, risk_improved=False,
                domains=domain_list,
                overall_improved=False, stagnant_domains=[],
            )
            plan_type = "first_time"
            stagnant  = []

        # Generate activity plan via Groq
        activity_plan_te = generate_activity_plan(
            age_months=age_months,
            risk_level=current_risk,
            weak_domains=weak_domains,
            top_reasons=top_reasons,
            plan_type=plan_type,
            stagnant_domains=stagnant,
        )

        escalation_needed = (
            current_risk == "high" and
            plan_type == "escalated"
        )

        logger.info(
            f"Activity plan generated for child {child_id}: "
            f"risk={current_risk}, type={plan_type}, weak={weak_domains}"
        )

        return ActivityPlanResponse(
            child_id=child_id,
            age_months=age_months,
            risk_level=current_risk,
            comparison=comparison,
            activity_plan_te=activity_plan_te,
            plan_type=plan_type,
            weak_domains=weak_domains,
            escalation_needed=escalation_needed,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Activity plan error for {child_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))