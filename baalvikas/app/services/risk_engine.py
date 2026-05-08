"""
Multi-Dimensional Risk Engine
==============================
Combines video-based behavioral scores WITH structured ECD data
(nutrition, developmental quotients, neuro-behavioral) to produce
a comprehensive, clinically-credible risk classification.

This powers Problem A: AI-Enabled Early Identification & Risk Stratification
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from loguru import logger


# ── Risk levels ────────────────────────────────────────────────────────────
RISK_HIGH   = "HIGH_RISK"
RISK_MEDIUM = "MEDIUM_RISK"
RISK_LOW    = "LOW_RISK"

# ── Domain labels (for intervention targeting) ──────────────────────────────
DOMAIN_LABELS = {
    "gm":  "Gross Motor",
    "fm":  "Fine Motor",
    "lc":  "Language & Communication",
    "cog": "Cognitive",
    "se":  "Social-Emotional",
}


@dataclass
class RiskEngineInput:
    """
    All inputs to the risk engine.
    Video scores are optional (e.g., infant assessments won't have them).
    Structured ECD data is optional (e.g., new children not in dataset yet).
    """
    age_months: int

    # Video-based scores (0.0–1.0) — from existing MediaPipe/audio pipeline
    speech_score:     Optional[float] = None
    attention_score:  Optional[float] = None
    hearing_score:    Optional[float] = None
    expression_score: Optional[float] = None

    # Structured ECD data — from Supabase ecd_* tables or infant assessment form
    # Developmental delays (0=no delay, 1=delay present)
    gm_delay:  int = 0
    fm_delay:  int = 0
    lc_delay:  int = 0
    cog_delay: int = 0
    se_delay:  int = 0

    # Developmental Quotient scores (DQ) — 100 = normal, <70 = significant delay
    gm_dq:  Optional[float] = None
    fm_dq:  Optional[float] = None
    lc_dq:  Optional[float] = None
    cog_dq: Optional[float] = None
    se_dq:  Optional[float] = None
    composite_dq: Optional[float] = None

    # Neuro-behavioral
    autism_risk:   str = "Low"   # Low / Moderate / High
    adhd_risk:     str = "Low"
    behavior_risk: str = "Low"

    # Nutrition
    nutrition_risk:  str = "Low"   # Low / Moderate / High
    nutrition_score: int = 0
    underweight: int = 0
    stunting:    int = 0
    wasting:     int = 0

    # Environment
    home_stimulation_score:         Optional[int] = None
    parent_child_interaction_score: Optional[int] = None
    language_exposure:              str = "Adequate"

    # Infant-specific observation checklist scores (0.0–1.0)
    # Only used for 0–18 month assessments
    social_smile_response:    Optional[float] = None
    visual_tracking_response: Optional[float] = None
    sound_response:           Optional[float] = None
    motor_milestone_score:    Optional[float] = None
    vocalization_score:       Optional[float] = None


@dataclass
class RiskEngineOutput:
    """Complete risk assessment result."""
    final_category:    str                 # HIGH_RISK / MEDIUM_RISK / LOW_RISK
    composite_score:   int                 # 0–100 (higher = more risk)
    confidence:        str                 # High / Medium / Low
    assessment_method: str                 # VIDEO_ONLY / STRUCTURED_ONLY / MULTI_MODAL / INFANT_CHECKLIST

    # Domain-level breakdown
    delayed_domains:   List[str]           # e.g., ["Language & Communication", "Cognitive"]
    domain_scores: Dict[str, float]        # per-domain DQ or proxy scores

    # Flags for recommendations
    needs_nutrition_intervention: bool
    needs_neuro_referral:         bool
    needs_immediate_referral:     bool

    # Narrative
    top_reasons:   List[str]
    risk_summary:  str


def compute_risk(inp: RiskEngineInput) -> RiskEngineOutput:
    """
    Main entry point.
    Uses a weighted point system (based on dataset's Baseline_Risk_Logic)
    combined with video scores where available.
    """
    score = 0
    reasons = []
    delayed_domains = []
    domain_scores = {}

    assessment_method = _determine_method(inp)

    # ── BLOCK 1: Developmental Delay Domains (each delay = +5 pts) ─────────
    delay_map = {
        "gm": inp.gm_delay, "fm": inp.fm_delay,
        "lc": inp.lc_delay, "cog": inp.cog_delay, "se": inp.se_delay
    }
    for domain, delay in delay_map.items():
        if delay:
            score += 5
            label = DOMAIN_LABELS[domain]
            delayed_domains.append(label)
            reasons.append(f"{label} delay identified")

    # ── BLOCK 2: Developmental Quotient scores ─────────────────────────────
    dq_map = {
        "gm": inp.gm_dq, "fm": inp.fm_dq,
        "lc": inp.lc_dq, "cog": inp.cog_dq, "se": inp.se_dq
    }
    for domain, dq in dq_map.items():
        if dq is not None:
            domain_scores[DOMAIN_LABELS[domain]] = round(dq, 1)
            if dq < 70:
                score += 8
                label = DOMAIN_LABELS[domain]
                if label not in delayed_domains:
                    delayed_domains.append(label)
                    reasons.append(f"Low {label} DQ ({dq:.0f})")
            elif dq < 85:
                score += 3
                reasons.append(f"Borderline {DOMAIN_LABELS[domain]} DQ ({dq:.0f})")

    if inp.composite_dq is not None and inp.composite_dq < 70:
        score += 5
        reasons.append(f"Low Composite DQ ({inp.composite_dq:.0f})")

    # ── BLOCK 3: Neuro-Behavioral ──────────────────────────────────────────
    autism_pts   = {"High": 15, "Moderate": 8, "Low": 0}
    adhd_pts     = {"High": 8,  "Moderate": 4, "Low": 0}
    behavior_pts = {"High": 5,  "Moderate": 2, "Low": 0}

    autism_score = autism_pts.get(inp.autism_risk, 0)
    if autism_score > 0:
        score += autism_score
        reasons.append(f"Autism risk: {inp.autism_risk}")

    adhd_s = adhd_pts.get(inp.adhd_risk, 0)
    if adhd_s > 0:
        score += adhd_s
        reasons.append(f"ADHD risk: {inp.adhd_risk}")

    behavior_s = behavior_pts.get(inp.behavior_risk, 0)
    if behavior_s > 0:
        score += behavior_s
        reasons.append(f"Behavioral concerns: {inp.behavior_risk}")

    # ── BLOCK 4: Nutrition ─────────────────────────────────────────────────
    nutrition_pts = {"High": 10, "Moderate": 5, "Low": 0}
    nut_s = nutrition_pts.get(inp.nutrition_risk, 0)
    if nut_s > 0:
        score += nut_s
        reasons.append(f"Nutrition risk: {inp.nutrition_risk}")

    if inp.wasting:
        score += 5
        reasons.append("Wasting detected (acute malnutrition)")

    # ── BLOCK 5: Environment & Caregiving ──────────────────────────────────
    if inp.home_stimulation_score is not None and inp.home_stimulation_score < 4:
        score += 5
        reasons.append("Low home stimulation environment")

    if inp.parent_child_interaction_score is not None and inp.parent_child_interaction_score < 3:
        score += 3
        reasons.append("Low parent-child interaction")

    if inp.language_exposure == "Inadequate":
        score += 3
        reasons.append("Inadequate language exposure at home")

    # ── BLOCK 6: Video scores (if available) ───────────────────────────────
    has_video = any(v is not None for v in [
        inp.speech_score, inp.attention_score,
        inp.hearing_score, inp.expression_score
    ])

    if has_video:
        video_risk_score = _compute_video_risk_score(inp)
        score += video_risk_score
        if inp.speech_score is not None and inp.speech_score < 0.45:
            reasons.append(f"Low speech response ({inp.speech_score:.0%})")
        if inp.attention_score is not None and inp.attention_score < 0.45:
            reasons.append(f"Low attention engagement ({inp.attention_score:.0%})")
        if inp.hearing_score is not None and inp.hearing_score < 0.45:
            reasons.append(f"Poor hearing response ({inp.hearing_score:.0%})")

    # ── BLOCK 7: Infant checklist (0–18 months) ────────────────────────────
    if assessment_method == "INFANT_CHECKLIST":
        infant_score = _compute_infant_checklist_score(inp)
        score += infant_score["points"]
        reasons.extend(infant_score["reasons"])
        domain_scores.update(infant_score["domains"])

    # ── FINAL CLASSIFICATION ───────────────────────────────────────────────
    category = _classify(score)
    confidence = _estimate_confidence(inp, has_video, assessment_method)

    needs_neuro_referral   = inp.autism_risk == "High" or inp.adhd_risk == "High"
    needs_immediate_referral = (
        category == RISK_HIGH or
        inp.autism_risk == "High" or
        (inp.composite_dq is not None and inp.composite_dq < 70) or
        inp.wasting == 1
    )
    needs_nutrition = inp.nutrition_risk in ("High", "Moderate") or inp.wasting == 1

    summary = _build_summary(category, score, delayed_domains, inp.age_months)

    logger.info(
        f"RiskEngine: age={inp.age_months}m method={assessment_method} "
        f"score={score} → {category}"
    )

    return RiskEngineOutput(
        final_category=category,
        composite_score=min(score, 100),
        confidence=confidence,
        assessment_method=assessment_method,
        delayed_domains=delayed_domains,
        domain_scores=domain_scores,
        needs_nutrition_intervention=needs_nutrition,
        needs_neuro_referral=needs_neuro_referral,
        needs_immediate_referral=needs_immediate_referral,
        top_reasons=reasons[:6],   # top 6 for display
        risk_summary=summary,
    )


# ── Private helpers ─────────────────────────────────────────────────────────

def _determine_method(inp: RiskEngineInput) -> str:
    has_video    = inp.speech_score is not None
    has_checklist = inp.social_smile_response is not None
    has_structured = any([inp.gm_dq, inp.fm_dq, inp.lc_dq, inp.composite_dq])

    if inp.age_months <= 18 or has_checklist:
        return "INFANT_CHECKLIST"
    if has_video and has_structured:
        return "MULTI_MODAL"
    if has_video:
        return "VIDEO_ONLY"
    return "STRUCTURED_ONLY"


def _compute_video_risk_score(inp: RiskEngineInput) -> int:
    """Convert video scores to risk points with age-aware thresholds.

    18-36 months (toddler): lower thresholds because toddlers naturally
    have less clear speech, shorter attention spans, and less expressive
    facial movement than 3-5yr olds. Using 3-5yr thresholds on toddlers
    would over-flag healthy children as medium/high risk.

    37+ months (preschool): original calibrated thresholds.
    """
    pts = 0
    def check(score, threshold_high, threshold_med, pts_high, pts_med):
        if score is None: return 0
        if score <= threshold_high: return pts_high
        if score <= threshold_med:  return pts_med
        return 0

    is_toddler = 18 < inp.age_months <= 36

    if is_toddler:
        # Toddler thresholds (18-36m) — more lenient, developmentally appropriate
        pts += check(inp.speech_score,    0.22, 0.40, 10, 4)
        pts += check(inp.attention_score, 0.22, 0.40, 10, 4)
        pts += check(inp.hearing_score,   0.22, 0.40,  8, 3)
        pts += check(inp.expression_score,0.22, 0.40,  5, 2)
    else:
        # Preschool thresholds (37m+) — original calibrated values
        pts += check(inp.speech_score,    0.35, 0.55, 10, 4)
        pts += check(inp.attention_score, 0.35, 0.55, 10, 4)
        pts += check(inp.hearing_score,   0.35, 0.55,  8, 3)
        pts += check(inp.expression_score,0.35, 0.55,  5, 2)

    return pts


def _compute_infant_checklist_score(inp: RiskEngineInput) -> Dict:
    """Score infant behavioral observation checklist."""
    pts = 0
    reasons = []
    domains = {}

    checks = [
        ("social_smile_response",    "Social Smile",      0.4, 8, 4),
        ("visual_tracking_response", "Visual Tracking",   0.4, 8, 4),
        ("sound_response",           "Sound Response",    0.4, 8, 4),
        ("motor_milestone_score",    "Motor Milestones",  0.5, 10, 5),
        ("vocalization_score",       "Vocalization",      0.4, 6, 3),
    ]

    for attr, label, threshold, pts_fail, pts_partial in checks:
        val = getattr(inp, attr, None)
        if val is None:
            continue
        domains[label] = round(val * 100, 1)
        if val < threshold:
            pts += pts_fail
            reasons.append(f"Concerns in {label} ({val:.0%})")
        elif val < threshold + 0.2:
            pts += pts_partial
            reasons.append(f"Borderline {label} ({val:.0%})")

    return {"points": pts, "reasons": reasons, "domains": domains}


def _classify(score: int) -> str:
    if score >= 25:
        return RISK_HIGH
    if score >= 12:
        return RISK_MEDIUM
    return RISK_LOW


def _estimate_confidence(inp: RiskEngineInput, has_video: bool, method: str) -> str:
    data_sources = sum([
        has_video,
        inp.composite_dq is not None,
        inp.autism_risk != "Low",
        inp.nutrition_risk != "Low",
        inp.home_stimulation_score is not None,
        inp.social_smile_response is not None,
    ])
    if data_sources >= 4: return "High"
    if data_sources >= 2: return "Medium"
    return "Low"


def _build_summary(category: str, score: int, delayed_domains: List[str], age_months: int) -> str:
    age_str = f"{age_months // 12} years" if age_months >= 12 else f"{age_months} months"

    if category == RISK_HIGH:
        domain_text = f" with delays in {', '.join(delayed_domains)}" if delayed_domains else ""
        return (
            f"Child aged {age_str} shows high developmental risk (score: {score}){domain_text}. "
            "Immediate evaluation and referral recommended."
        )
    if category == RISK_MEDIUM:
        return (
            f"Child aged {age_str} shows moderate developmental risk (score: {score}). "
            "Close monitoring and structured intervention activities recommended."
        )
    return (
        f"Child aged {age_str} shows typical developmental progress (score: {score}). "
        "Continue routine stimulation and monthly check-ins."
    )


# ── Utility: Build RiskEngineInput from Supabase ECD records ───────────────

def build_input_from_ecd_records(
    age_months: int,
    dev_risk:   Optional[Dict]  = None,
    da:         Optional[Dict]  = None,
    neuro:      Optional[Dict]  = None,
    nutrition:  Optional[Dict]  = None,
    env:        Optional[Dict]  = None,
    video_scores: Optional[Dict] = None,
) -> RiskEngineInput:
    """
    Convenience builder — takes raw Supabase row dicts from each table
    and constructs a RiskEngineInput for compute_risk().
    """
    inp = RiskEngineInput(age_months=age_months)

    if dev_risk:
        inp.gm_delay  = dev_risk.get("gm_delay", 0) or 0
        inp.fm_delay  = dev_risk.get("fm_delay", 0) or 0
        inp.lc_delay  = dev_risk.get("lc_delay", 0) or 0
        inp.cog_delay = dev_risk.get("cog_delay", 0) or 0
        inp.se_delay  = dev_risk.get("se_delay", 0) or 0

    if da:
        inp.gm_dq        = da.get("gm_dq")
        inp.fm_dq        = da.get("fm_dq")
        inp.lc_dq        = da.get("lc_dq")
        inp.cog_dq       = da.get("cog_dq")
        inp.se_dq        = da.get("se_dq")
        inp.composite_dq = da.get("composite_dq")

    if neuro:
        inp.autism_risk   = neuro.get("autism_risk", "Low") or "Low"
        inp.adhd_risk     = neuro.get("adhd_risk", "Low") or "Low"
        inp.behavior_risk = neuro.get("behavior_risk", "Low") or "Low"

    if nutrition:
        inp.nutrition_risk  = nutrition.get("nutrition_risk", "Low") or "Low"
        inp.nutrition_score = nutrition.get("nutrition_score", 0) or 0
        inp.underweight     = nutrition.get("underweight", 0) or 0
        inp.stunting        = nutrition.get("stunting", 0) or 0
        inp.wasting         = nutrition.get("wasting", 0) or 0

    if env:
        inp.home_stimulation_score         = env.get("home_stimulation_score")
        inp.parent_child_interaction_score = env.get("parent_child_interaction_score")
        inp.language_exposure              = env.get("language_exposure", "Adequate") or "Adequate"

    if video_scores:
        inp.speech_score     = video_scores.get("speech")
        inp.attention_score  = video_scores.get("attention")
        inp.hearing_score    = video_scores.get("hearing")
        inp.expression_score = video_scores.get("expression")

    return inp