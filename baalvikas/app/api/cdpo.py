"""
CDPO Analytics API — Role-Based District Filtering
====================================================
- CDPO role: pass ?district=Chittoor → sees only their district
- Supervisor role: no district param → sees all data
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Optional, Dict, Any
from loguru import logger

from app.services.supabase import SupabaseService

router = APIRouter()


def db():
    return SupabaseService.get_client()


# ── Health ───────────────────────────────────────────────────────────────────

@router.get("/health")
async def health():
    return {"status": "healthy", "service": "cdpo"}


# ── 1. Overview ──────────────────────────────────────────────────────────────

@router.get("/overview")
async def get_overview(district: Optional[str] = Query(None)):
    """
    Top-level numbers for CDPO/Supervisor dashboard.
    Risk distribution is UNIFIED:
      - For children who have a live screening → use last_risk_level from children table
      - For children with no live screening yet → fall back to ecd_baseline_risk
    Shows all three risk tiers (High / Medium / Low) plus live screening activity stats.
    """
    try:
        client = db()
        from datetime import datetime, timezone

        # ── Fetch all scoped children ──
        # For supervisor: paginate to ensure recently-added children (beyond row 1000) are included
        if district:
            children = client.table("children").select("*").eq("district", district).limit(2000).execute().data or []
        else:
            page1 = client.table("children").select("*").range(0, 999).execute().data or []
            page2 = client.table("children").select("*").range(1000, 1999).execute().data or []
            children = page1 + page2
        total = len(children)

        ecd_ids = [c["ecd_child_id"] for c in children if c.get("ecd_child_id")]
        uuids   = [c["id"] for c in children if c.get("id")]

        def table_select(table: str, col: str, ids: list, fields: str):
            q = client.table(table).select(fields)
            if ids:
                q = q.in_(col, ids)
            else:
                q = q.limit(2000)
            return q.execute().data or []

        # ── ECD baseline map (fallback for unscreened children) ──
        risk_data = table_select("ecd_baseline_risk", "ecd_child_id",
                                 ecd_ids if district else [], "ecd_child_id, baseline_category")
        ecd_risk_map = {r["ecd_child_id"]: r.get("baseline_category") for r in risk_data}

        # ── Query screening_sessions DIRECTLY for live activity stats ──
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        uuids_set = set(uuids)

        if district and uuids:
            all_sessions = client.table("screening_sessions").select(
                "child_id, screened_at, final_category"
            ).in_("child_id", uuids).limit(2000).execute().data or []
        else:
            all_sessions = client.table("screening_sessions").select(
                "child_id, screened_at, final_category"
            ).limit(2000).execute().data or []

        logger.info(f"Fetched {len(all_sessions)} sessions for scope district={district!r}")

        # Latest session per child — normalize UUIDs to lowercase
        uuids_set_lower = {u.lower() for u in uuids_set}
        latest_session: dict = {}
        for s in all_sessions:
            cid = (s.get("child_id") or "").lower()
            if not cid:
                continue
            if district and cid not in uuids_set_lower:
                continue
            prev = latest_session.get(cid)
            if prev is None or (s.get("screened_at") or "") > (prev.get("screened_at") or ""):
                latest_session[cid] = s

        logger.info(f"overview: {len(all_sessions)} sessions → {len(latest_session)} unique children screened (district={district!r})")

        # Live activity counts
        live_screened_ids = set(latest_session.keys())
        live_total = len(live_screened_ids)
        unscreened = total - live_total
        screening_pct = round(live_total / total * 100, 1) if total else 0

        # Distinct children screened this month
        this_month_children = {
            (s["child_id"] or "").lower() for s in all_sessions
            if s.get("screened_at", "") >= month_start
            and (not district or (s.get("child_id") or "").lower() in uuids_set_lower)
        }
        screened_this_month = len(this_month_children)

        # ── Unified risk distribution (live session takes priority over ECD baseline) ──
        _normalize = {"HIGH_RISK": "High", "MEDIUM_RISK": "Medium", "LOW_RISK": "Low",
                      "HIGH_POTENTIAL": "Low", "High": "High", "Medium": "Medium", "Low": "Low"}

        risk_counts = {"High": 0, "Medium": 0, "Low": 0}

        for child in children:
            uid = (child.get("id") or "").lower()
            sess = latest_session.get(uid)

            if sess:
                normalized = _normalize.get(sess.get("final_category"), "Low")
                risk_counts[normalized] += 1
            else:
                ecd_id = child.get("ecd_child_id")
                ecd_cat = ecd_risk_map.get(ecd_id) if ecd_id else None
                normalized = _normalize.get(ecd_cat, "Low") if ecd_cat else "Low"
                risk_counts[normalized] += 1

        # ── Outcomes ──
        outcome_data = table_select("outcomes", "child_id", uuids if district else [],
                                    "exit_high_risk, reduction_in_delay_months, domain_improvement")
        exited          = sum(1 for r in outcome_data if r.get("exit_high_risk") is True)
        delay_vals      = [r["reduction_in_delay_months"] for r in outcome_data
                           if r.get("reduction_in_delay_months") is not None]
        domain_improved = sum(1 for r in outcome_data if r.get("domain_improvement") is True)
        avg_reduction   = round(sum(delay_vals) / len(delay_vals), 1) if delay_vals else 0

        # ── Referrals ──
        ref_data            = table_select("referrals", "child_id", uuids if district else [], "status")
        total_referrals     = len(ref_data)
        completed_referrals = sum(1 for r in ref_data if r.get("status") == "Completed")

        # ── Nutrition & Autism ──
        nut_data    = table_select("ecd_nutrition", "ecd_child_id",
                                   ecd_ids if district else [], "nutrition_risk")
        nut_high    = sum(1 for r in nut_data if r.get("nutrition_risk") == "High")
        nb_data     = table_select("ecd_neuro_behavioral", "ecd_child_id",
                                   ecd_ids if district else [], "autism_risk")
        autism_high = sum(1 for r in nb_data if r.get("autism_risk") == "High")

        return {
            "total_children":   total,
            "district_scope":   district or "All Andhra Pradesh",

            "risk_distribution": risk_counts,
            "high_risk_percent":   round(risk_counts["High"]   / total * 100, 1) if total else 0,
            "medium_risk_percent": round(risk_counts["Medium"] / total * 100, 1) if total else 0,
            "low_risk_percent":    round(risk_counts["Low"]    / total * 100, 1) if total else 0,

            "screening_activity": {
                "total_live_screenings":    live_total,
                "screened_this_month":      screened_this_month,
                "unscreened_children":      unscreened,
                "screening_completion_pct": screening_pct,
            },

            "outcomes": {
                "exited_high_risk":           exited,
                "exit_rate_percent":          round(exited / risk_counts["High"] * 100, 1) if risk_counts["High"] else 0,
                "avg_delay_reduction_months": avg_reduction,
                "domain_improved_count":      domain_improved,
            },
            "referrals": {
                "total_triggered": total_referrals,
                "completed":       completed_referrals,
                "completion_rate": round(completed_referrals / total_referrals * 100, 1) if total_referrals else 0,
            },
            "nutrition_high_risk": nut_high,
            "autism_high_risk":    autism_high,
        }

    except Exception as e:
        logger.error(f"CDPO overview error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── 2. District Stats ────────────────────────────────────────────────────────

@router.get("/district-stats")
async def get_district_stats(district: Optional[str] = Query(None)):
    """
    Per-district breakdown.
    CDPO: returns only their district (single row).
    Supervisor: returns all districts.
    """
    try:
        client = db()

        # Try view first
        try:
            view_q = client.table("vw_district_stats").select("*")
            if district:
                view_q = view_q.eq("district", district)
            res = view_q.execute()
            if res.data:
                return {"districts": res.data}
        except Exception:
            pass

        # Manual fallback
        child_q = client.table("children").select("id, ecd_child_id, district, mandal")
        if district:
            child_q = child_q.eq("district", district)
        children = child_q.execute().data or []

        baseline  = client.table("ecd_baseline_risk").select("ecd_child_id, baseline_category").limit(2000).execute().data or []
        outcomes  = client.table("outcomes").select("ecd_child_id, exit_high_risk, reduction_in_delay_months").limit(2000).execute().data or []
        referrals = client.table("referrals").select("ecd_child_id, status").limit(2000).execute().data or []

        baseline_map = {r["ecd_child_id"]: r for r in baseline if r.get("ecd_child_id")}
        outcome_map  = {r["ecd_child_id"]: r for r in outcomes  if r.get("ecd_child_id")}

        ref_by_ecd: Dict[str, list] = {}
        for r in referrals:
            eid = r.get("ecd_child_id")
            if eid:
                ref_by_ecd.setdefault(eid, []).append(r)

        districts_agg: Dict[str, Any] = {}
        for child in children:
            d = child.get("district") or "Unknown"
            if d not in districts_agg:
                districts_agg[d] = {
                    "district": d, "total_children": 0,
                    "high_risk_count": 0, "medium_risk_count": 0, "low_risk_count": 0,
                    "exited_high_risk": 0, "referrals_triggered": 0, "referrals_completed": 0,
                    "_delays": [],
                }
            dd = districts_agg[d]
            dd["total_children"] += 1
            eid = child.get("ecd_child_id")
            cat = baseline_map.get(eid, {}).get("baseline_category", "")
            if cat == "High": dd["high_risk_count"] += 1
            elif cat == "Medium": dd["medium_risk_count"] += 1
            elif cat == "Low": dd["low_risk_count"] += 1
            oc = outcome_map.get(eid, {})
            if oc.get("exit_high_risk") is True: dd["exited_high_risk"] += 1
            if oc.get("reduction_in_delay_months") is not None:
                dd["_delays"].append(oc["reduction_in_delay_months"])
            for ref in ref_by_ecd.get(eid, []):
                dd["referrals_triggered"] += 1
                if ref.get("status") == "Completed": dd["referrals_completed"] += 1

        result = []
        for d, stats in districts_agg.items():
            delays = stats.pop("_delays")
            stats["avg_delay_reduction"] = round(sum(delays) / len(delays), 1) if delays else 0
            stats["exit_rate_percent"] = round(
                stats["exited_high_risk"] / stats["high_risk_count"] * 100, 1
            ) if stats["high_risk_count"] else 0
            # Expose both naming conventions so frontend works either way
            stats["high_risk"]   = stats["high_risk_count"]
            stats["medium_risk"] = stats["medium_risk_count"]
            stats["low_risk"]    = stats["low_risk_count"]
            stats["pending_followups"] = 0   # populated from sessions if needed
            result.append(stats)

        result.sort(key=lambda x: x["high_risk_count"], reverse=True)
        return {"districts": result}

    except Exception as e:
        logger.error(f"District stats error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── 3. Center Performance ────────────────────────────────────────────────────

@router.get("/center-performance")
async def get_center_performance(district: Optional[str] = Query(None)):
    """
    Per-center breakdown combining live screening activity + ECD baseline data.
    """
    try:
        client = db()
        from datetime import datetime, timezone, timedelta

        cutoff_30d = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()

        if district:
            children = client.table("children").select("*").eq("district", district).limit(2000).execute().data or []
        else:
            page1 = client.table("children").select("*").range(0, 999).execute().data or []
            page2 = client.table("children").select("*").range(1000, 1999).execute().data or []
            children = page1 + page2

        # ── ECD baseline (for context column only) ──
        all_ecd_ids = [c["ecd_child_id"] for c in children if c.get("ecd_child_id")]
        ecd_ids_set = set(all_ecd_ids)
        baseline_rows = client.table("ecd_baseline_risk").select(
            "ecd_child_id, baseline_category"
        ).limit(2000).execute().data or []
        ecd_risk_map = {
            r["ecd_child_id"]: r.get("baseline_category")
            for r in baseline_rows
            if r.get("ecd_child_id") in ecd_ids_set
        }

        # ── Pending follow-ups ──
        all_uuids_set = {c["id"] for c in children if c.get("id")}
        if district:
            all_uuids = list(all_uuids_set)
            pending_rows = client.table("screening_sessions").select(
                "child_id, followup_required, followup_completed"
            ).in_("child_id", all_uuids).eq("followup_required", True).eq(
                "followup_completed", False
            ).execute().data or []
        else:
            pending_rows = client.table("screening_sessions").select(
                "child_id, followup_required, followup_completed"
            ).eq("followup_required", True).eq(
                "followup_completed", False
            ).limit(2000).execute().data or []
        pending_by_child = {(r["child_id"] or "").lower() for r in pending_rows if r.get("child_id")}

        # ── Live screening sessions ──
        all_uuids_list = [c["id"] for c in children if c.get("id")]
        all_uuids_set2 = set(all_uuids_list)

        if district and all_uuids_list:
            live_sessions = client.table("screening_sessions").select(
                "child_id, screened_at, final_category"
            ).in_("child_id", all_uuids_list).limit(2000).execute().data or []
        else:
            live_sessions = client.table("screening_sessions").select(
                "child_id, screened_at, final_category"
            ).limit(2000).execute().data or []

        all_uuids_set2_lower = {u.lower() for u in all_uuids_set2}
        latest_per_child: dict = {}
        for s in live_sessions:
            cid = (s.get("child_id") or "").lower()
            if not cid:
                continue
            if district and cid not in all_uuids_set2_lower:
                continue
            prev = latest_per_child.get(cid)
            if prev is None or (s.get("screened_at") or "") > (prev.get("screened_at") or ""):
                latest_per_child[cid] = s

        if latest_per_child:
            matches = sum(1 for c in children if (c.get("id") or "").lower() in latest_per_child)
            logger.info(f"center-perf: {len(live_sessions)} sessions → {len(latest_per_child)} unique, {matches} matched (district={district!r})")
        else:
            logger.info(f"center-perf: {len(live_sessions)} sessions → 0 unique (district={district!r})")

        # ── Aggregate per center ──
        _normalize = {
            "HIGH_RISK": "High", "MEDIUM_RISK": "Medium", "LOW_RISK": "Low",
            "HIGH_POTENTIAL": "Low", "High": "High", "Medium": "Medium", "Low": "Low"
        }

        centers: Dict[int, Any] = {}
        for child in children:
            code = child.get("awc_code")
            if not code:
                continue

            if code not in centers:
                centers[code] = {
                    "awc_code":              code,
                    "mandal":                child.get("mandal"),
                    "district":              child.get("district"),
                    "total_children":        0,
                    "screened_last_30_days": 0,
                    "never_screened":        0,
                    "live_high_risk":        0,
                    "live_medium_risk":      0,
                    "live_low_risk":         0,
                    "pending_followups":     0,
                    "ecd_baseline_high":     0,
                    "last_screening_date":   None,
                }

            cc  = centers[code]
            uid = (child.get("id") or "").lower()
            cc["total_children"] += 1

            sess = latest_per_child.get(uid)

            if sess:
                live_date = sess.get("screened_at", "")
                live_risk = sess.get("final_category")

                if live_date >= cutoff_30d:
                    cc["screened_last_30_days"] += 1

                normalized = _normalize.get(live_risk, "Low") if live_risk else "Low"
                if normalized == "High":
                    cc["live_high_risk"] += 1
                elif normalized == "Medium":
                    cc["live_medium_risk"] += 1
                else:
                    cc["live_low_risk"] += 1

                if cc["last_screening_date"] is None or live_date > cc["last_screening_date"]:
                    cc["last_screening_date"] = live_date
            else:
                cc["never_screened"] += 1

            if uid in pending_by_child:
                cc["pending_followups"] += 1

            ecd_id = child.get("ecd_child_id")
            if ecd_id and ecd_risk_map.get(ecd_id) == "High":
                cc["ecd_baseline_high"] += 1

        result = []
        for cc in centers.values():
            tot = cc["total_children"]
            screened = tot - cc["never_screened"]
            cc["screening_completion_pct"] = round(screened / tot * 100, 1) if tot else 0
            cc["total_screened"] = screened
            result.append(cc)

        result.sort(key=lambda x: (
            -x["screened_last_30_days"],
            -x["live_high_risk"],
            -x["total_children"],
        ))

        total_screened_all = sum(c["total_screened"] for c in result)
        total_high_all     = sum(c["live_high_risk"]    for c in result)
        total_pending_all  = sum(c["pending_followups"] for c in result)

        logger.info(f"center-perf summary: {len(result)} centers, {total_screened_all} screened, {total_high_all} high risk")
        return {
            "centers": result,
            "summary": {
                "total_centers":   len(result),
                "total_screened":  total_screened_all,
                "total_high_risk": total_high_all,
                "total_pending":   total_pending_all,
            }
        }

    except Exception as e:
        logger.error(f"Center performance error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── 4. Impact Metrics (ECD baseline) ─────────────────────────────────────────

@router.get("/impact-metrics")
async def get_impact_metrics(district: Optional[str] = Query(None)):
    try:
        client = db()

        child_q = client.table("children").select("id, ecd_child_id")
        if district:
            child_q = child_q.eq("district", district)
        children  = child_q.execute().data or []
        ecd_ids   = [c["ecd_child_id"] for c in children if c.get("ecd_child_id")]
        uuids     = [c["id"] for c in children if c.get("id")]

        def scoped(table: str, id_col: str, ids: list, fields: str):
            q = client.table(table).select(fields)
            if district and ids:
                q = q.in_(id_col, ids)
            return q.execute().data or []

        outcomes      = scoped("outcomes", "child_id", uuids,
                               "exit_high_risk, reduction_in_delay_months, domain_improvement, autism_risk_change")
        baseline      = scoped("ecd_baseline_risk", "ecd_child_id", ecd_ids,
                               "ecd_child_id, baseline_category")
        referrals     = scoped("referrals", "child_id", uuids,
                               "referral_type, referral_reason, status")
        dev_risk      = scoped("ecd_developmental_risk", "ecd_child_id", ecd_ids,
                               "gm_delay, fm_delay, lc_delay, cog_delay, se_delay")
        interventions = scoped("interventions", "child_id", uuids,
                               "improvement_status")

        total_high   = sum(1 for r in baseline if r.get("baseline_category") == "High")
        total_medium = sum(1 for r in baseline if r.get("baseline_category") == "Medium")
        exited          = sum(1 for r in outcomes if r.get("exit_high_risk") is True)
        domain_improved = sum(1 for r in outcomes if r.get("domain_improvement") is True)
        autism_improved = sum(1 for r in outcomes if r.get("autism_risk_change") == "Improved")
        delay_vals      = [r["reduction_in_delay_months"] for r in outcomes
                           if r.get("reduction_in_delay_months") is not None]
        avg_reduction   = round(sum(delay_vals) / len(delay_vals), 2) if delay_vals else 0

        domain_counts = {"GM": 0, "FM": 0, "LC": 0, "COG": 0, "SE": 0}
        for r in dev_risk:
            for code, col in [("GM","gm_delay"),("FM","fm_delay"),("LC","lc_delay"),
                               ("COG","cog_delay"),("SE","se_delay")]:
                if r.get(col):
                    domain_counts[code] += 1

        domain_labels = {"GM":"Gross Motor","FM":"Fine Motor",
                         "LC":"Language","COG":"Cognitive","SE":"Social-Emotional"}

        ref_types: Dict[str, int] = {}
        for r in referrals:
            rt = r.get("referral_type") or "Unknown"
            ref_types[rt] = ref_types.get(rt, 0) + 1

        improvement: Dict[str, int] = {}
        for r in interventions:
            s = r.get("improvement_status") or "Unknown"
            improvement[s] = improvement.get(s, 0) + 1

        return {
            "district_scope": district or "All Andhra Pradesh",
            "summary": {
                "total_high_risk": total_high, "total_medium_risk": total_medium,
                "exited_high_risk": exited,
                "exit_rate_percent": round(exited / total_high * 100, 1) if total_high else 0,
                "domain_improved_count": domain_improved,
                "avg_delay_reduction_months": avg_reduction,
                "autism_improved_count": autism_improved,
            },
            "domain_delay_prevalence": [
                {"domain": domain_labels[k], "code": k, "count": v}
                for k, v in domain_counts.items()
            ],
            "referral_breakdown": [{"type": k, "count": v} for k, v in ref_types.items()],
            "improvement_distribution": [{"status": k, "count": v} for k, v in improvement.items()],
            "delay_reduction_histogram": _histogram(delay_vals),
        }

    except Exception as e:
        logger.error(f"Impact metrics error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── 5. Alerts ────────────────────────────────────────────────────────────────

@router.get("/alerts")
async def get_alerts(district: Optional[str] = Query(None), limit: int = Query(20)):
    """
    Returns HIGH_RISK children needing attention from TWO sources:
    1. Live screenings: screening_sessions where final_category=HIGH_RISK + followup_completed=False
    2. ECD baseline: ecd_baseline_risk High + pending interventions
    Deduplicates by child UUID. alert_source field tells the CDPO where it came from.
    """
    try:
        client = db()

        if district:
            children = client.table("children").select(
                "id, ecd_child_id, age_months, gender, full_name, mandal, district, awc_code"
            ).eq("district", district).limit(2000).execute().data or []
        else:
            fields = "id, ecd_child_id, age_months, gender, full_name, mandal, district, awc_code"
            page1 = client.table("children").select(fields).range(0, 999).execute().data or []
            page2 = client.table("children").select(fields).range(1000, 1999).execute().data or []
            children = page1 + page2

        if not children:
            return {"alerts": [], "total_pending": 0}

        child_map = {c["id"].lower(): c for c in children if c.get("id")}
        all_uuids = list(child_map.keys())

        # ── Source 1: Live HIGH_RISK with pending follow-up ──
        live_alerts: Dict[str, Dict] = {}
        if district and all_uuids:
            orig_uuids = [c["id"] for c in children if c.get("id")]
            live_rows = client.table("screening_sessions").select(
                "child_id, screened_at, final_category, followup_required, followup_completed"
            ).in_("child_id", orig_uuids).eq(
                "final_category", "HIGH_RISK"
            ).eq("followup_completed", False).order(
                "screened_at", desc=True
            ).limit(200).execute().data or []
        else:
            live_rows = client.table("screening_sessions").select(
                "child_id, screened_at, final_category, followup_required, followup_completed"
            ).eq("final_category", "HIGH_RISK").eq(
                "followup_completed", False
            ).order("screened_at", desc=True).limit(200).execute().data or []

        for row in live_rows:
            cid = (row.get("child_id") or "").lower()
            if cid and cid in child_map and cid not in live_alerts:
                live_alerts[cid] = row

        logger.info(f"alerts: {len(live_rows)} HIGH_RISK sessions → {len(live_alerts)} unique live alerts (district={district!r})")

        # ── Source 2: ECD baseline High ──
        ecd_ids_all = [c["ecd_child_id"] for c in children if c.get("ecd_child_id")]
        ecd_alerts: Dict[str, Dict] = {}
        ecd_to_uuid = {c["ecd_child_id"]: c["id"].lower() for c in children if c.get("ecd_child_id") and c.get("id")}

        baseline = client.table("ecd_baseline_risk").select(
            "ecd_child_id"
        ).eq("baseline_category", "High").limit(2000).execute().data or []

        high_ecd_ids = {r["ecd_child_id"] for r in baseline}
        ecd_ids_set = set(ecd_ids_all)

        for ecd_id in high_ecd_ids:
            if ecd_id not in ecd_ids_set:
                continue
            uid = ecd_to_uuid.get(ecd_id)
            if uid:
                ecd_alerts[uid] = {"ecd_child_id": ecd_id}

        # ── Referral map ──
        alert_uuids_lower = list(set(live_alerts.keys()) | set(ecd_alerts.keys()))
        orig_alert_uuids = [child_map[u]["id"] for u in alert_uuids_lower if u in child_map]
        ref_map: Dict[str, Dict] = {}
        if orig_alert_uuids:
            refs = client.table("referrals").select(
                "child_id, referral_type, referral_reason, priority"
            ).in_("child_id", orig_alert_uuids).execute().data or []
            ref_map = {(r["child_id"] or "").lower(): r for r in refs if r.get("child_id")}

        # ── Build unified alert list ──
        seen: set = set()
        alerts = []

        for uid, sess in live_alerts.items():
            if uid in seen:
                continue
            seen.add(uid)
            child = child_map.get(uid, {})
            ref   = ref_map.get(uid, {})
            alerts.append({
                "child_id":        child.get("ecd_child_id", uid),
                "child_uuid":      uid,
                "child_name":      child.get("full_name"),
                "age_months":      child.get("age_months"),
                "gender":          child.get("gender"),
                "mandal":          child.get("mandal"),
                "district":        child.get("district"),
                "awc_code":        child.get("awc_code"),
                "screened_at":     sess.get("screened_at"),
                "referral_type":   ref.get("referral_type", "Developmental Assessment"),
                "referral_reason": ref.get("referral_reason", "HIGH_RISK detected in live screening"),
                "priority":        ref.get("priority", "High"),
                "alert_type":      "PENDING_FOLLOWUP",
                "alert_source":    "live_screening",
            })

        for uid in ecd_alerts:
            if uid in seen:
                continue
            seen.add(uid)
            child = child_map.get(uid, {})
            ref   = ref_map.get(uid, {})
            alerts.append({
                "child_id":        child.get("ecd_child_id", uid),
                "child_uuid":      uid,
                "child_name":      child.get("full_name"),
                "age_months":      child.get("age_months"),
                "gender":          child.get("gender"),
                "mandal":          child.get("mandal"),
                "district":        child.get("district"),
                "awc_code":        child.get("awc_code"),
                "screened_at":     None,
                "referral_type":   ref.get("referral_type"),
                "referral_reason": ref.get("referral_reason"),
                "priority":        ref.get("priority", "High"),
                "alert_type":      "PENDING_FOLLOWUP",
                "alert_source":    "ecd_baseline",
            })

        alerts.sort(key=lambda x: (0 if x["alert_source"] == "live_screening" else 1))
        return {"alerts": alerts[:limit], "total_pending": len(alerts)}

    except Exception as e:
        logger.error(f"Alerts error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── 6. Child Profile ─────────────────────────────────────────────────────────

@router.get("/child/{ecd_child_id}")
async def get_child_ecd_profile(ecd_child_id: str):
    try:
        client = db()

        def by_ecd(table: str) -> dict:
            try:
                r = client.table(table).select("*").eq("ecd_child_id", ecd_child_id).execute()
                return r.data[0] if r.data else {}
            except Exception:
                return {}

        child_res = client.table("children").select("id").eq("ecd_child_id", ecd_child_id).execute()
        child_uuid = child_res.data[0]["id"] if child_res.data else None

        def by_uuid(table: str) -> dict:
            if not child_uuid:
                return {}
            try:
                r = client.table(table).select("*").eq("child_id", child_uuid).execute()
                return r.data[0] if r.data else {}
            except Exception:
                return {}

        return {
            "registration":             by_ecd("children"),
            "developmental_risk":       by_ecd("ecd_developmental_risk"),
            "developmental_assessment": by_ecd("ecd_developmental_assessment"),
            "neuro_behavioral":         by_ecd("ecd_neuro_behavioral"),
            "nutrition":                by_ecd("ecd_nutrition"),
            "environment":              by_ecd("ecd_environment"),
            "risk_classification":      by_ecd("ecd_risk_classification"),
            "behaviour_indicators":     by_ecd("ecd_behaviour_indicators"),
            "baseline_risk":            by_ecd("ecd_baseline_risk"),
            "referral":                 by_uuid("referrals"),
            "intervention":             by_uuid("interventions"),
            "outcomes":                 by_uuid("outcomes"),
        }

    except Exception as e:
        logger.error(f"Child ECD profile error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── 7. Live Impact Metrics ───────────────────────────────────────────────────

@router.get("/live-impact-metrics")
async def get_live_impact_metrics(district: Optional[str] = Query(None)):
    """
    Computes real longitudinal impact from screening_sessions table.
    Shows child trajectories, weekly risk trends, domain score trends,
    and intervention effectiveness from live AI screenings.
    """
    try:
        from collections import defaultdict
        from datetime import datetime, timezone

        client = db()

        # Step 1: Get children scoped by district (paginated for supervisor/all-state)
        children = []
        child_page_size = 1000
        max_child_pages = 50  # safety cap: 50k children
        for page in range(max_child_pages):
            start = page * child_page_size
            end = start + child_page_size - 1

            child_q = client.table("children").select("id, full_name, awc_code, mandal, district").range(start, end)
            if district:
                child_q = child_q.eq("district", district)

            rows = child_q.execute().data or []
            children.extend(rows)

            if len(rows) < child_page_size:
                break

        if not children:
            return _empty_live_impact(district)

        child_uuid_map = {
            (c.get("id") or "").lower(): c
            for c in children
            if c.get("id")
        }
        child_uuid_set = set(child_uuid_map.keys())

        if not child_uuid_set:
            return _empty_live_impact(district)

        # Step 2: Fetch screening sessions with pagination so latest rows are never dropped
        all_sessions = []
        session_page_size = 1000
        max_session_pages = 200  # safety cap: 200k sessions
        for page in range(max_session_pages):
            start = page * session_page_size
            end = start + session_page_size - 1
            try:
                rows = client.table("screening_sessions").select("*").order("screened_at", desc=True).range(start, end).execute().data or []
            except Exception as page_err:
                logger.warning(f"live-impact session page {page} error: {page_err}")
                continue

            if not rows:
                break

            for s in rows:
                cid = (s.get("child_id") or "").lower()
                if cid in child_uuid_set:
                    all_sessions.append(s)

            if len(rows) < session_page_size:
                break

        if all_sessions and len(all_sessions) >= session_page_size * max_session_pages:
            logger.warning("live-impact reached session pagination safety cap")

        if not all_sessions:
            return _empty_live_impact(district)

        # Step 3: Group sessions by child_id and compute dynamic period window
        child_sessions: Dict[str, list] = defaultdict(list)
        parsed_times = []
        for s in all_sessions:
            cid = (s.get("child_id") or "").lower()
            if cid not in child_uuid_set:
                continue
            if not s.get("screened_at"):
                continue

            child_sessions[cid].append(s)
            try:
                parsed_times.append(datetime.fromisoformat(s["screened_at"].replace("Z", "+00:00")))
            except Exception:
                pass

        if not child_sessions:
            return _empty_live_impact(district)

        for sess in child_sessions.values():
            sess.sort(key=lambda r: r.get("screened_at") or "")

        if parsed_times:
            pilot_start = min(parsed_times)
            pilot_end = max(parsed_times)
        else:
            now = datetime.now(timezone.utc)
            pilot_start = now
            pilot_end = now

        def _fmt_date(dt: datetime) -> str:
            return dt.strftime("%b %d, %Y").replace(" 0", " ")

        pilot_period = f"{_fmt_date(pilot_start)} - {_fmt_date(pilot_end)}"

        # Step 4: Trajectory per multi-session child
        risk_order = {"LOW_RISK": 0, "MEDIUM_RISK": 1, "HIGH_RISK": 2}
        improved = deteriorated = stable = 0
        persistent_high_risk = []
        trajectory_details = []

        for child_id, sess in child_sessions.items():
            if len(sess) < 2:
                continue
            first = sess[0]
            latest = sess[-1]
            first_rank = risk_order.get(first.get("final_category"), 1)
            latest_rank = risk_order.get(latest.get("final_category"), 1)

            if latest_rank < first_rank:
                trajectory = "improved"
                improved += 1
            elif latest_rank > first_rank:
                trajectory = "deteriorated"
                deteriorated += 1
            else:
                trajectory = "stable"
                stable += 1

            # Persistent high risk: 3+ sessions all HIGH_RISK -> auto-escalate
            if len(sess) >= 3 and all(s.get("final_category") == "HIGH_RISK" for s in sess):
                child_info = child_uuid_map.get((child_id or "").lower(), {})
                try:
                    t0 = datetime.fromisoformat(sess[0]["screened_at"].replace("Z", "+00:00"))
                    t1 = datetime.fromisoformat(sess[-1]["screened_at"].replace("Z", "+00:00"))
                    days = (t1 - t0).days
                except Exception:
                    days = 0
                persistent_high_risk.append({
                    "child_id": child_id,
                    "session_count": len(sess),
                    "awc_code": child_info.get("awc_code"),
                    "mandal": child_info.get("mandal"),
                    "days_monitored": days,
                })

            # Domain score delta
            def _safe_score(session: dict, key: str) -> float:
                return float(session.get(key) or 0)

            def _scores(s: dict) -> dict:
                return {
                    "speech": _safe_score(s, "speech_language_score"),
                    "attention": _safe_score(s, "attention_engagement_score"),
                    "hearing": _safe_score(s, "hearing_response_score"),
                    "expression": _safe_score(s, "expression_engagement_score"),
                }

            fs, ls = _scores(first), _scores(latest)
            domain_change = {k: round((ls[k] - fs[k]) * 100, 1) for k in fs}

            trajectory_details.append({
                "child_id": child_id,
                "session_count": len(sess),
                "first_risk": first.get("final_category", "LOW_RISK"),
                "latest_risk": latest.get("final_category", "LOW_RISK"),
                "trajectory": trajectory,
                "first_screened": (first.get("screened_at") or "")[:10],
                "latest_screened": (latest.get("screened_at") or "")[:10],
                "domain_change": domain_change,
            })

        # Step 5: Weekly trend bucketed from dynamic start
        weekly_map: Dict[str, Any] = {}

        for s in all_sessions:
            try:
                ts = datetime.fromisoformat(s["screened_at"].replace("Z", "+00:00"))
                week_num = int((ts - pilot_start).days // 7) + 1
                if week_num < 1:
                    week_num = 1
                week_label = f"Week {week_num}"
            except Exception:
                week_label = "Week 1"

            if week_label not in weekly_map:
                weekly_map[week_label] = {
                    "week": week_label,
                    "High": 0,
                    "Medium": 0,
                    "Low": 0,
                    "total": 0,
                }
            cat = s.get("final_category", "")
            if cat == "HIGH_RISK":
                weekly_map[week_label]["High"] += 1
            elif cat == "MEDIUM_RISK":
                weekly_map[week_label]["Medium"] += 1
            elif cat == "LOW_RISK":
                weekly_map[week_label]["Low"] += 1
            weekly_map[week_label]["total"] += 1

        weekly_trend = sorted(
            weekly_map.values(),
            key=lambda x: int(str(x.get("week", "Week 1")).split(" ")[-1]),
        )

        # Step 6: Domain score averages per week
        domain_weekly: Dict[str, Any] = {}
        for s in all_sessions:
            try:
                ts = datetime.fromisoformat(s["screened_at"].replace("Z", "+00:00"))
                week_num = int((ts - pilot_start).days // 7) + 1
                if week_num < 1:
                    week_num = 1
                wk = f"Week {week_num}"
            except Exception:
                wk = "Week 1"

            if wk not in domain_weekly:
                domain_weekly[wk] = {
                    "week": wk,
                    "speech": [],
                    "attention": [],
                    "hearing": [],
                    "expression": [],
                }
            domain_weekly[wk]["speech"].append(float(s.get("speech_language_score") or 0))
            domain_weekly[wk]["attention"].append(float(s.get("attention_engagement_score") or 0))
            domain_weekly[wk]["hearing"].append(float(s.get("hearing_response_score") or 0))
            domain_weekly[wk]["expression"].append(float(s.get("expression_engagement_score") or 0))

        domain_trend = []
        for wk, data in sorted(domain_weekly.items(), key=lambda kv: int(str(kv[0]).split(" ")[-1])):
            def avg(lst):
                return round(sum(lst) / len(lst) * 100, 1) if lst else 0

            domain_trend.append({
                "week": wk,
                "speech": avg(data["speech"]),
                "attention": avg(data["attention"]),
                "hearing": avg(data["hearing"]),
                "expression": avg(data["expression"]),
            })

        # Step 7: Intervention effectiveness
        multi_ids = [cid for cid, s in child_sessions.items() if len(s) >= 2]
        high_starters = [
            cid for cid in multi_ids
            if child_sessions[cid][0].get("final_category") == "HIGH_RISK"
        ]
        high_improved = [
            cid for cid in high_starters
            if risk_order.get(child_sessions[cid][-1].get("final_category"), 2) < 2
        ]
        effectiveness = round(len(high_improved) / len(high_starters) * 100, 1) if high_starters else 0

        return {
            "district_scope": district or "All Andhra Pradesh",
            "pilot_period": pilot_period,
            "summary": {
                "total_sessions": sum(len(s) for s in child_sessions.values()),
                "total_children_screened": len(child_sessions),
                "multi_session_children": len(multi_ids),
                "improved": improved,
                "deteriorated": deteriorated,
                "stable": stable,
                "persistent_high_risk_count": len(persistent_high_risk),
                "intervention_effectiveness_rate": effectiveness,
                "high_risk_starters": len(high_starters),
                "high_risk_improved": len(high_improved),
            },
            "weekly_trend": weekly_trend,
            "domain_trend": domain_trend,
            "trajectory_details": sorted(
                trajectory_details,
                key=lambda x: {"improved": 0, "deteriorated": 1, "stable": 2}[x["trajectory"]],
            )[:12],
            "persistent_high_risk": persistent_high_risk,
        }

    except Exception as e:
        logger.error(f"Live impact metrics error: {e}")
        # Return safe empty response; dashboard degrades gracefully
        return _empty_live_impact(district)


def _empty_live_impact(district: Optional[str], pilot_period: str = "No live screenings yet"):
    return {
        "district_scope": district or "All Andhra Pradesh",
        "pilot_period":   pilot_period,
        "summary": {
            "total_sessions": 0, "total_children_screened": 0,
            "multi_session_children": 0, "improved": 0,
            "deteriorated": 0, "stable": 0,
            "persistent_high_risk_count": 0,
            "intervention_effectiveness_rate": 0,
            "high_risk_starters": 0, "high_risk_improved": 0,
        },
        "weekly_trend": [], "domain_trend": [],
        "trajectory_details": [], "persistent_high_risk": [],
    }


# ── Helper ────────────────────────────────────────────────────────────────────

def _histogram(values: list, buckets: int = 6) -> list:
    if not values:
        return []
    mn, mx = min(values), max(values)
    if mn == mx:
        return [{"range": str(mn), "count": len(values)}]
    step = (mx - mn) / buckets
    result = []
    for i in range(buckets):
        lo = mn + i * step
        hi = lo + step
        count = sum(1 for v in values if lo <= v < hi)
        result.append({"range": f"{lo:.1f}–{hi:.1f}", "count": count})
    return result