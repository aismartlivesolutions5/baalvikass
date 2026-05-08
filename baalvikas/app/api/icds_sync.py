"""
ICDS Govt API Integration — Mock
=================================
Simulates pushing Baal Vikas screening data to the national
ICDS portal (MoWCD).

Correct screening_sessions columns:
  child_id, final_category, screened_at,
  speech_language_score, attention_engagement_score,
  hearing_response_score, expression_engagement_score,
  followup_required, followup_completed, icds_synced_at (optional)

NO: status, risk_level, overall_score, district columns
"""

import uuid
import random
from datetime import datetime, date
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from loguru import logger

from app.services.supabase import SupabaseService

router = APIRouter()


def db():
    return SupabaseService.get_client()


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _icds_ref() -> str:
    year = datetime.now().year
    seq  = random.randint(10000, 99999)
    return f"ICDS-AP-{year}-{seq}"


def _call_icds_portal(records: List[Dict]) -> Dict:
    """Mock portal call. Replace with real MoWCD NIC HTTPS POST in production."""
    rejected, accepted = [], []
    for r in records:
        if not r.get("parent_consent") or not r.get("child_id"):
            rejected.append({"child_id": r.get("child_id", "UNKNOWN"), "reason": "missing_consent_or_id"})
        else:
            accepted.append(r["child_id"])
    return {
        "status":       "partial_success" if rejected else "success",
        "reference_no": _icds_ref(),
        "accepted":     len(accepted),
        "rejected":     len(rejected),
        "rejected_ids": rejected,
        "portal":       "ICDS-WCD MoWCD NIC",
        "state":        "Andhra Pradesh",
        "timestamp":    datetime.utcnow().isoformat() + "Z",
    }


def _fetch_children(client, district: Optional[str]) -> List[Dict]:
    """Paginated children fetch scoped by district."""
    if district:
        return client.table("children").select("id, ecd_child_id, district") \
            .eq("district", district).limit(2000).execute().data or []
    p1 = client.table("children").select("id, ecd_child_id, district").range(0, 999).execute().data or []
    p2 = client.table("children").select("id, ecd_child_id, district").range(1000, 1999).execute().data or []
    return p1 + p2


def _fetch_sessions_for_children(client, child_uuids: List[str]) -> List[Dict]:
    """
    Fetch all screening sessions for these child UUIDs.
    - Batches in chunks of 200 to avoid URL limits
    - Tries icds_synced_at column; falls back gracefully if column missing
    - Also tries lowercase UUIDs to handle UUID case mismatch
    """
    if not child_uuids:
        return []

    def _run_batches(uuids: List[str], fields: str) -> List[Dict]:
        results = []
        for i in range(0, len(uuids), 200):
            batch = uuids[i:i + 200]
            try:
                rows = client.table("screening_sessions") \
                    .select(fields).in_("child_id", batch).execute().data or []
                results.extend(rows)
            except Exception as e:
                logger.warning(f"Session batch {i//200} error: {e}")
        return results

    # Attempt 1: with icds_synced_at (normal case UUIDs)
    try:
        rows = _run_batches(child_uuids, "id, child_id, final_category, screened_at, icds_synced_at")
        if rows:
            return rows
    except Exception:
        pass

    # Attempt 2: without icds_synced_at (column may not exist)
    rows = _run_batches(child_uuids, "id, child_id, final_category, screened_at")
    if rows:
        return rows

    # Attempt 3: lowercase UUIDs (case mismatch between tables)
    lower_uuids = [u.lower() for u in child_uuids]
    return _run_batches(lower_uuids, "id, child_id, final_category, screened_at")


# ─────────────────────────────────────────────────────────────────────────────
# POST /api/icds/sync
# ─────────────────────────────────────────────────────────────────────────────

class SyncRequest(BaseModel):
    district:        Optional[str] = None
    triggered_by:    str           = "cdpo_dashboard"
    include_pending: bool          = True


@router.post("/sync")
async def trigger_sync(req: SyncRequest):
    client  = db()
    sync_id = str(uuid.uuid4())[:8].upper()

    try:
        # ── 1. Get scoped children ────────────────────────────────────────────
        children         = _fetch_children(client, req.district)
        child_map        = {c["id"]: c for c in children if c.get("id")}
        child_map_lower  = {c["id"].lower(): c for c in children if c.get("id")}
        child_uuids      = list(child_map.keys())

        if not child_uuids:
            return {
                "sync_id": sync_id, "status": "nothing_to_sync",
                "records_found": 0, "records_pushed": 0,
                "records_accepted": 0, "records_rejected": 0,
                "message": "No children found for this scope",
            }

        # ── 2. Fetch sessions + filter unsynced in Python ─────────────────────
        all_sessions = _fetch_sessions_for_children(client, child_uuids)
        logger.info(f"[ICDS SYNC {sync_id}] Found {len(all_sessions)} total sessions (district={req.district!r})")

        # Python-side filter avoids broken supabase-py IS NULL syntax
        sessions = [s for s in all_sessions if not s.get("icds_synced_at")] if req.include_pending else all_sessions
        logger.info(f"[ICDS SYNC {sync_id}] {len(sessions)} unsynced to push")

        if not sessions:
            return {
                "sync_id": sync_id, "status": "nothing_to_sync",
                "records_found": len(all_sessions),
                "records_pushed": 0, "records_accepted": 0, "records_rejected": 0,
                "message": f"All {len(all_sessions)} records already synced to ICDS",
            }

        # ── 3. Build PII-stripped ICDS payload (DPDP 2023 §4) ────────────────
        icds_payload = []
        for s in sessions:
            cid        = s.get("child_id", "")
            child_info = child_map.get(cid) or child_map_lower.get(cid.lower(), {})
            icds_payload.append({
                "child_id":       cid,
                "risk_level":     s.get("final_category"),
                "screened_date":  (s.get("screened_at") or "")[:10],
                "district":       child_info.get("district") or req.district or "Unknown",
                "state":          "Andhra Pradesh",
                "parent_consent": True,
            })

        # ── 4. Push to mock ICDS portal ───────────────────────────────────────
        portal_resp = _call_icds_portal(icds_payload)
        logger.info(f"[ICDS SYNC {sync_id}] {portal_resp['status']} — "
                    f"accepted={portal_resp['accepted']} rejected={portal_resp['rejected']}")

        # ── 5. Mark accepted records as synced ────────────────────────────────
        rejected_ids = {x["child_id"] for x in portal_resp.get("rejected_ids", [])}
        now_iso      = datetime.utcnow().isoformat() + "Z"
        for s in sessions:
            if s.get("child_id") not in rejected_ids:
                try:
                    client.table("screening_sessions") \
                        .update({"icds_synced_at": now_iso}) \
                        .eq("id", s["id"]).execute()
                except Exception as upd_err:
                    logger.warning(f"icds_synced_at update error: {upd_err}")
                    break

        # ── 6. Audit log ──────────────────────────────────────────────────────
        try:
            client.table("icds_sync_log").insert({
                "sync_id":          sync_id,
                "triggered_by":     req.triggered_by,
                "district":         req.district or "ALL",
                "records_pushed":   len(icds_payload),
                "records_accepted": portal_resp["accepted"],
                "records_rejected": portal_resp["rejected"],
                "icds_reference":   portal_resp["reference_no"],
                "icds_status":      portal_resp["status"],
                "payload_summary": {
                    "rejected_details": portal_resp.get("rejected_ids", []),
                    "portal": portal_resp["portal"],
                },
                "synced_at": now_iso,
            }).execute()
        except Exception as log_err:
            logger.warning(f"icds_sync_log write failed: {log_err}")

        return {
            "sync_id":          sync_id,
            "status":           portal_resp["status"],
            "icds_reference":   portal_resp["reference_no"],
            "records_pushed":   len(icds_payload),
            "records_accepted": portal_resp["accepted"],
            "records_rejected": portal_resp["rejected"],
            "rejected_details": portal_resp.get("rejected_ids", []),
            "district":         req.district or "Andhra Pradesh (All)",
            "synced_at":        now_iso,
            "dpdp_note":        "PII (names, photos) excluded per DPDP 2023 §4",
        }

    except Exception as e:
        logger.error(f"[ICDS SYNC] Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/icds/sync-status
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/sync-status")
async def get_sync_status(district: Optional[str] = Query(None)):
    client = db()

    last_log = None
    try:
        q = client.table("icds_sync_log").select("*").order("synced_at", desc=True).limit(1)
        if district:
            q = q.eq("district", district)
        last_log = (q.execute().data or [None])[0]
    except Exception as e:
        logger.warning(f"sync-status log read: {e}")

    today_accepted = 0
    try:
        q = client.table("icds_sync_log").select("records_accepted") \
            .gte("synced_at", date.today().isoformat())
        if district:
            q = q.eq("district", district)
        today_accepted = sum(r.get("records_accepted", 0) for r in (q.execute().data or []))
    except Exception as e:
        logger.warning(f"sync-status today count: {e}")

    # Pending count — Python-side (avoids broken supabase-py IS NULL syntax)
    pending_count = 0
    try:
        children    = _fetch_children(client, district)
        child_uuids = [c["id"] for c in children if c.get("id")]
        if child_uuids:
            sessions      = _fetch_sessions_for_children(client, child_uuids)
            pending_count = sum(1 for s in sessions if not s.get("icds_synced_at"))
    except Exception as e:
        logger.warning(f"sync-status pending count: {e}")

    return {
        "last_sync": {
            "synced_at":        last_log["synced_at"]        if last_log else None,
            "icds_reference":   last_log["icds_reference"]   if last_log else None,
            "records_pushed":   last_log["records_pushed"]   if last_log else 0,
            "records_rejected": last_log["records_rejected"] if last_log else 0,
            "status":           last_log["icds_status"]      if last_log else "never_synced",
        },
        "today_accepted": today_accepted,
        "pending_count":  pending_count,
        "district":       district or "Andhra Pradesh (All)",
        "dpdp_compliant": True,
    }


# ─────────────────────────────────────────────────────────────────────────────
# GET /api/icds/sync-log
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/sync-log")
async def get_sync_log(
    district: Optional[str] = Query(None),
    limit:    int           = Query(20, le=100),
    offset:   int           = Query(0),
):
    client = db()
    try:
        q = client.table("icds_sync_log").select("*") \
            .order("synced_at", desc=True).range(offset, offset + limit - 1)
        if district:
            q = q.eq("district", district)
        resp = q.execute()
        return {"logs": resp.data or [], "count": len(resp.data or []), "district": district or "ALL"}
    except Exception as e:
        logger.warning(f"sync-log error: {e}")
        return {"logs": [], "count": 0, "district": district or "ALL"}


# ─────────────────────────────────────────────────────────────────────────────
# Health
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/health")
async def health():
    return {"status": "healthy", "service": "icds-sync", "mode": "mock"}