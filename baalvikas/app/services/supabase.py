from supabase import create_client, Client
from typing import Optional, Dict, Any, List
from datetime import datetime
from loguru import logger
from config import Config


class SupabaseServiceMeta(type):
    @property
    def supabase(cls) -> Client:
        return cls.get_client()


class SupabaseService(metaclass=SupabaseServiceMeta):

    _client: Optional[Client] = None

    @classmethod
    def get_client(cls) -> Client:
        if cls._client is None:
            try:
                Config.validate()
                key = Config.SUPABASE_SERVICE_KEY or Config.SUPABASE_ANON_KEY
                if not key:
                    raise ValueError("Missing Supabase API key. Set SUPABASE_SERVICE_KEY or SUPABASE_ANON_KEY.")
                cls._client = create_client(
                    Config.SUPABASE_URL,
                    key
                )
                if Config.SUPABASE_SERVICE_KEY:
                    logger.info("Supabase client initialized successfully (service role key)")
                else:
                    logger.warning(
                        "Supabase client initialized with anon key. Some writes may fail due to RLS policies."
                    )
            except Exception as e:
                logger.error(f"Failed to initialize Supabase client: {str(e)}")
                raise
        return cls._client

    # ── Screening Sessions ────────────────────────────────────────────────────

    @classmethod
    def store_screening_session(
        cls,
        child_id: str,
        worker_id: str,
        age_months: int,
        speech_score: float,
        attention_score: float,
        hearing_score: float,
        expression_score: float,
        final_category: str,
        top_reasons: List[str],
        output_summary: str,
        recommendations_worker_te: str,
        recommendations_parent_te: str,
        recommendations_doctor_te: str,
        prediction_method: str,
        capture_lat: float,
        capture_lng: float,
        cues: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        client = cls.get_client()

        session_data = {
            "child_id":                    child_id,
            "worker_id":                   worker_id,
            "age_months":                  age_months,
            "screened_at":                 datetime.utcnow().isoformat(),
            "speech_language_score":       speech_score,
            "attention_engagement_score":  attention_score,
            "hearing_response_score":      hearing_score,
            "expression_engagement_score": expression_score,
            "final_category":              final_category,
            "top_reasons":                 top_reasons,
            "output_summary":              output_summary,
            "recommendations_worker_te":   recommendations_worker_te,
            "recommendations_parent_te":   recommendations_parent_te,
            "recommendations_doctor_te":   recommendations_doctor_te,
            "prediction_method":           prediction_method,
            "followup_required":           final_category in ["MEDIUM_RISK", "HIGH_RISK"],
            "followup_completed":          False,
            "capture_lat":                 capture_lat,
            "capture_lng":                 capture_lng,
            "cues":                        cues,
        }

        # Gracefully drop optional fields if not in DB schema yet
        optional_fields = [
            "recommendations_doctor_te",
            "expression_engagement_score",
            "prediction_method",
        ]

        while True:
            try:
                response = client.table("screening_sessions").insert(session_data).execute()
                logger.info(f"Screening session stored for child_id: {child_id}")
                return response.data[0] if response.data else {}
            except Exception as e:
                error_text = str(e).lower()
                missing = next(
                    (f for f in optional_fields if f in error_text and f in session_data),
                    None
                )
                if missing:
                    logger.warning(f"Dropping optional field {missing} and retrying")
                    session_data.pop(missing)
                    continue
                logger.error(f"Failed to store screening session: {str(e)}")
                raise

    @classmethod
    def update_child_last_screening(
        cls,
        child_id: str,
        screened_at: str,
        final_category: str,
        overall_score: int,
    ) -> None:
        """
        Write the latest screening summary back to the children table so that
        CDPO / supervisor queries can read it without joining screening_sessions.
        Called immediately after every successful store_screening_session().
        """
        client = cls.get_client()
        try:
            client.table("children").update({
                "last_screening_date": screened_at,
                "last_risk_level":     final_category,
                "last_score":          overall_score,
            }).eq("id", child_id).execute()
            logger.info(f"Updated last screening on child {child_id}: {final_category} @ {screened_at}")
        except Exception as e:
            # Non-fatal — screening is already stored; just log the warning
            logger.warning(f"Could not update child last_screening fields for {child_id}: {e}")

    @classmethod
    def get_screening_results(cls, child_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        client = cls.get_client()
        try:
            response = (
                client.table("screening_sessions")
                .select("*")
                .eq("child_id", child_id)
                .order("screened_at", desc=True)
                .limit(limit)
                .execute()
            )
            logger.info(f"Fetched {len(response.data)} screening results for child: {child_id}")
            return response.data
        except Exception as e:
            logger.error(f"Failed to fetch screening results for child {child_id}: {str(e)}")
            raise

    @classmethod
    def update_followup_status(
        cls,
        session_id: str,
        followup_notes: str,
        followup_completed: bool = True
    ) -> Optional[Dict[str, Any]]:
        client = cls.get_client()
        update_data = {
            "followup_notes":       followup_notes,
            "followup_completed":   followup_completed,
            "followup_completed_at": datetime.utcnow().isoformat() if followup_completed else None,
        }
        try:
            response = (
                client.table("screening_sessions")
                .update(update_data)
                .eq("id", session_id)
                .execute()
            )
            if response.data:
                logger.info(f"Follow-up updated for session: {session_id}")
                return response.data[0]
            logger.warning(f"No session found: {session_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to update follow-up: {str(e)}")
            raise

    # ── Children ──────────────────────────────────────────────────────────────

    @classmethod
    def get_children_by_center(cls, awc_code: int) -> List[Dict[str, Any]]:
        """Fetch all children for a specific AWC center."""
        client = cls.get_client()
        try:
            response = (
                client.table("children")
                .select("*")
                .eq("awc_code", awc_code)
                .eq("is_active", True)
                .execute()
            )
            logger.info(f"Fetched {len(response.data)} children for AWC: {awc_code}")
            return response.data
        except Exception as e:
            logger.error(f"Failed to fetch children for AWC {awc_code}: {str(e)}")
            raise

    @classmethod
    def get_children_by_center_with_last_screening(cls, awc_code: int) -> List[Dict[str, Any]]:
        """Fetch children for a center with their latest screening attached."""
        client = cls.get_client()
        try:
            children = (
                client.table("children")
                .select("*")
                .eq("awc_code", awc_code)
                .eq("is_active", True)
                .execute()
            ).data

            if not children:
                return []

            child_ids = [c["id"] for c in children if c.get("id")]
            if not child_ids:
                return children

            sessions = (
                client.table("screening_sessions")
                .select(
                    "child_id, screened_at, final_category, "
                    "speech_language_score, attention_engagement_score, "
                    "hearing_response_score, expression_engagement_score"
                )
                .in_("child_id", child_ids)
                .order("screened_at", desc=True)
                .execute()
            ).data

            # Keep only the latest per child — normalize UUIDs to lowercase
            latest: Dict[str, Dict] = {}
            for s in sessions:
                cid = (s.get("child_id") or "").lower()
                if cid and cid not in latest:
                    latest[cid] = s

            for child in children:
                sess = latest.get((child.get("id") or "").lower())
                if not sess:
                    # Clear any stale DB column values so adapter sees no screening
                    child["last_screening_date"] = None
                    child["last_risk_level"]     = None
                    child["last_score"]          = None
                    continue

                sp  = float(sess.get("speech_language_score") or 0)
                att = float(sess.get("attention_engagement_score") or 0)
                hr  = float(sess.get("hearing_response_score") or 0)
                exp_raw = sess.get("expression_engagement_score")
                if exp_raw is None:
                    overall = round((sp * 0.4 + att * 0.4 + hr * 0.2) * 100)
                else:
                    exp = float(exp_raw or 0)
                    overall = round((sp * 0.35 + att * 0.30 + hr * 0.20 + exp * 0.15) * 100)

                child["last_screening_date"] = sess.get("screened_at")
                child["last_risk_level"]     = sess.get("final_category")
                child["last_score"]          = overall

            logger.info(f"Fetched {len(children)} children with screenings for AWC: {awc_code}")
            return children
        except Exception as e:
            logger.error(f"Failed to fetch children with screenings for AWC {awc_code}: {str(e)}")
            raise

    @classmethod
    def get_child_by_id(cls, child_id: str) -> Optional[Dict[str, Any]]:
        """Fetch child by UUID."""
        client = cls.get_client()
        try:
            response = client.table("children").select("*").eq("id", child_id).execute()
            if response.data:
                return response.data[0]
            logger.warning(f"No child found with id: {child_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to fetch child {child_id}: {str(e)}")
            raise

    @classmethod
    def get_child_by_student_id(cls, student_id: str) -> Optional[Dict[str, Any]]:
        """Fetch child by human-readable student_id (e.g. CHILD_001)."""
        client = cls.get_client()
        try:
            response = client.table("children").select("*").eq("student_id", student_id).execute()
            if response.data:
                return response.data[0]
            logger.warning(f"No child found with student_id: {student_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to fetch child by student_id {student_id}: {str(e)}")
            raise

    # ── Followups ─────────────────────────────────────────────────────────────

    @classmethod
    def get_followups_by_center(cls, awc_code: int) -> List[Dict[str, Any]]:
        """Fetch follow-ups for all children in an AWC center."""
        client = cls.get_client()
        try:
            response = (
                client.table("screening_sessions")
                .select("*, children!inner(*)")
                .eq("followup_required", True)
                .eq("children.awc_code", awc_code)
                .order("screened_at", desc=True)
                .execute()
            )
            logger.info(f"Fetched {len(response.data)} follow-ups for AWC: {awc_code}")
            return response.data
        except Exception as e:
            logger.error(f"Failed to fetch follow-ups for AWC {awc_code}: {str(e)}")
            raise

    # ── Users ─────────────────────────────────────────────────────────────────

    @classmethod
    def get_user_by_phone(cls, phone: str) -> Optional[Dict[str, Any]]:
        """Fetch user by phone number."""
        client = cls.get_client()
        try:
            response = client.table("users").select("*").eq("phone", phone).execute()
            if response.data:
                return response.data[0]
            return None
        except Exception as e:
            logger.error(f"Failed to fetch user by phone {phone}: {str(e)}")
            raise

    @classmethod
    def get_user_by_id(cls, user_id: str) -> Optional[Dict[str, Any]]:
        """Fetch user by UUID."""
        client = cls.get_client()
        try:
            response = client.table("users").select("*").eq("id", user_id).execute()
            if response.data:
                return response.data[0]
            return None
        except Exception as e:
            logger.error(f"Failed to fetch user {user_id}: {str(e)}")
            raise

    # ── ECD Structured Data ───────────────────────────────────────────────────

    @classmethod
    def get_ecd_profile(cls, ecd_child_id: str) -> Dict[str, Any]:
        """Fetch full ECD structured data for a dataset child."""
        client = cls.get_client()

        def fetch(table: str) -> Dict:
            try:
                r = client.table(table).select("*").eq("ecd_child_id", ecd_child_id).execute()
                return r.data[0] if r.data else {}
            except Exception:
                return {}

        return {
            "developmental_risk":       fetch("ecd_developmental_risk"),
            "developmental_assessment": fetch("ecd_developmental_assessment"),
            "neuro_behavioral":         fetch("ecd_neuro_behavioral"),
            "nutrition":                fetch("ecd_nutrition"),
            "environment":              fetch("ecd_environment"),
            "risk_classification":      fetch("ecd_risk_classification"),
            "behaviour_indicators":     fetch("ecd_behaviour_indicators"),
            "baseline_risk":            fetch("ecd_baseline_risk"),
        }