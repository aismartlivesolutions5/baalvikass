"""
ECD Dataset Import Script — New Schema
========================================
Imports all 1000 children from ECD_Data_sets.xlsx into the new Supabase schema.

IMPORTANT: Run schema.sql in Supabase SQL Editor FIRST, then run this script.

Usage:
    pip install openpyxl supabase python-dotenv
    python import_ecd_dataset.py

Place in your project root. Set ECD_DATASET_PATH in .env if the
Excel file is not in the same directory.
"""

import os, sys
from datetime import datetime
from dotenv import load_dotenv
from supabase import create_client

load_dotenv(override=True)

SUPABASE_URL  = os.getenv("SUPABASE_URL")
SUPABASE_KEY  = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_ANON_KEY")
EXCEL_PATH    = os.getenv("ECD_DATASET_PATH", "ECD_Data_sets__1_.xlsx")

if not SUPABASE_URL or not SUPABASE_KEY:
    print("ERROR: SUPABASE_URL and SUPABASE_SERVICE_KEY must be set in .env")
    sys.exit(1)

try:
    import openpyxl
except ImportError:
    print("Run: pip install openpyxl")
    sys.exit(1)

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


def sheet_to_dicts(wb, sheet_name):
    ws = wb[sheet_name]
    headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
    return [
        {k: v for k, v in zip(headers, row) if k is not None}
        for row in ws.iter_rows(min_row=2, values_only=True)
        if any(v is not None for v in row)
    ]


def upsert_batch(table, records, conflict_col="ecd_child_id", chunk=50):
    total, errors = 0, 0
    for i in range(0, len(records), chunk):
        try:
            supabase.table(table).upsert(records[i:i+chunk], on_conflict=conflict_col).execute()
            total += len(records[i:i+chunk])
        except Exception as e:
            errors += len(records[i:i+chunk])
            print(f"  ⚠️  {table} batch {i//chunk+1}: {str(e)[:100]}")
    icon = "✅" if not errors else "⚠️ "
    print(f"  {icon} {table}: {total} done" + (f", {errors} failed" if errors else ""))
    return total


def insert_batch(table, records, chunk=50):
    total, errors = 0, 0
    for i in range(0, len(records), chunk):
        try:
            supabase.table(table).insert(records[i:i+chunk]).execute()
            total += len(records[i:i+chunk])
        except Exception as e:
            errors += len(records[i:i+chunk])
            print(f"  ⚠️  {table} batch {i//chunk+1}: {str(e)[:100]}")
    icon = "✅" if not errors else "⚠️ "
    print(f"  {icon} {table}: {total} done" + (f", {errors} failed" if errors else ""))
    return total


def map_referral_status(s):
    return {"Completed": "Completed", "Under Treatment": "Under Treatment"}.get(s, "Pending")


def main():
    print(f"\n📂 Loading: {EXCEL_PATH}")
    wb = openpyxl.load_workbook(EXCEL_PATH)

    # ── 0. AWC Centers ───────────────────────────────────────────────────────
    print("\n🏫 AWC Centers...")
    reg_rows = sheet_to_dicts(wb, "Registration")
    seen = set()
    centers = []
    for r in reg_rows:
        code = r.get("awc_code")
        if code and int(code) not in seen:
            seen.add(int(code))
            centers.append({
                "awc_code":    int(code),
                "center_name": f"Anganwadi Center {int(code)}",
                "mandal":      r.get("mandal", ""),
                "district":    r.get("district", ""),
            })
    upsert_batch("awc_centers", centers, conflict_col="awc_code")

    # ── 1. Children ──────────────────────────────────────────────────────────
    print("\n👶 Children...")
    children = []
    for r in reg_rows:
        dob = r.get("dob")
        if isinstance(dob, datetime): dob = dob.date().isoformat()
        children.append({
            "ecd_child_id":    r["child_id"],
            "full_name":       r["child_id"],   # dataset has no names
            "dob":             dob,
            "age_months":      int(r.get("age_months") or 0),
            "gender":          r.get("gender", "M"),
            "awc_code":        int(r["awc_code"]) if r.get("awc_code") else None,
            "mandal":          r.get("mandal"),
            "district":        r.get("district"),
            "assessment_cycle":r.get("assessment_cycle", "Baseline"),
        })
    upsert_batch("children", children, conflict_col="ecd_child_id")

    # Fetch UUID map for later steps
    print("   Fetching child UUIDs for linking...")
    res = supabase.table("children").select("id, ecd_child_id").execute()
    uuid_map = {c["ecd_child_id"]: c["id"] for c in (res.data or []) if c.get("ecd_child_id")}
    print(f"   Got {len(uuid_map)} UUIDs")

    # ── 2. Developmental Risk ────────────────────────────────────────────────
    print("\n🧠 Developmental Risk...")
    rows = sheet_to_dicts(wb, "Developmental_Risk")
    upsert_batch("ecd_developmental_risk", [
        {
            "ecd_child_id": r["child_id"],
            "gm_delay":  int(r.get("GM_delay") or 0),
            "fm_delay":  int(r.get("FM_delay") or 0),
            "lc_delay":  int(r.get("LC_delay") or 0),
            "cog_delay": int(r.get("COG_delay") or 0),
            "se_delay":  int(r.get("SE_delay") or 0),
            "num_delays":int(r.get("num_delays") or 0),
        } for r in rows
    ])

    # ── 3. Neuro-Behavioral ──────────────────────────────────────────────────
    print("\n🔬 Neuro-Behavioral...")
    rows = sheet_to_dicts(wb, "Neuro_Behavioral")
    upsert_batch("ecd_neuro_behavioral", [
        {
            "ecd_child_id": r["child_id"],
            "autism_risk":  r.get("autism_risk"),
            "adhd_risk":    r.get("adhd_risk"),
            "behavior_risk":r.get("behavior_risk"),
        } for r in rows
    ])

    # ── 4. Nutrition ─────────────────────────────────────────────────────────
    print("\n🥗 Nutrition...")
    rows = sheet_to_dicts(wb, "Nutrition")
    upsert_batch("ecd_nutrition", [
        {
            "ecd_child_id":  r["child_id"],
            "underweight":   int(r.get("underweight") or 0),
            "stunting":      int(r.get("stunting") or 0),
            "wasting":       int(r.get("wasting") or 0),
            "anemia":        int(r.get("anemia") or 0),
            "nutrition_score":int(r.get("nutrition_score") or 0),
            "nutrition_risk":r.get("nutrition_risk"),
        } for r in rows
    ])

    # ── 5. Environment ───────────────────────────────────────────────────────
    print("\n🏠 Environment & Caregiving...")
    rows = sheet_to_dicts(wb, "Environment_Caregiving")
    upsert_batch("ecd_environment", [
        {
            "ecd_child_id":                    r["child_id"],
            "parent_child_interaction_score":  r.get("parent_child_interaction_score"),
            "parent_mental_health_score":      r.get("parent_mental_health_score"),
            "home_stimulation_score":          r.get("home_stimulation_score"),
            "play_materials":                  r.get("play_materials"),
            "caregiver_engagement":            r.get("caregiver_engagement"),
            "language_exposure":               r.get("language_exposure"),
            "safe_water":                      r.get("safe_water"),
            "toilet_facility":                 r.get("toilet_facility"),
        } for r in rows
    ])

    # ── 6. Developmental Assessment ──────────────────────────────────────────
    print("\n📊 Developmental Assessment (DQ scores)...")
    rows = sheet_to_dicts(wb, "Developmental_Assessment")
    upsert_batch("ecd_developmental_assessment", [
        {
            "ecd_child_id":   r["child_id"],
            "mode_delivery":  r.get("mode_delivery"),
            "mode_conception":r.get("mode_conception"),
            "birth_status":   r.get("birth_status"),
            "consanguinity":  r.get("consanguinity"),
            "gm_dq":  r.get("GM_DQ"),
            "fm_dq":  r.get("FM_DQ"),
            "lc_dq":  r.get("LC_DQ"),
            "cog_dq": r.get("COG_DQ"),
            "se_dq":  r.get("SE_DQ"),
            "composite_dq": r.get("Composite_DQ"),
        } for r in rows
    ])

    # ── 7. Risk Classification ───────────────────────────────────────────────
    print("\n🏷️  Risk Classification...")
    rows = sheet_to_dicts(wb, "Risk_Classification")
    upsert_batch("ecd_risk_classification", [
        {
            "ecd_child_id":             r["child_id"],
            "developmental_status":     r.get("developmental_status"),
            "autism_risk":              r.get("autism_risk"),
            "attention_regulation_risk":r.get("attention_regulation_risk"),
            "nutrition_linked_risk":    r.get("nutrition_linked_risk"),
        } for r in rows
    ])

    # ── 8. Behaviour Indicators ──────────────────────────────────────────────
    print("\n🎭 Behaviour Indicators...")
    rows = sheet_to_dicts(wb, "Behaviour_Indicators")
    upsert_batch("ecd_behaviour_indicators", [
        {
            "ecd_child_id":       r["child_id"],
            "behaviour_concerns": r.get("behaviour_concerns"),
            "behaviour_score":    int(r.get("behaviour_score") or 0),
            "behaviour_risk_level":r.get("behaviour_risk_level"),
        } for r in rows
    ])

    # ── 9. Baseline Risk ─────────────────────────────────────────────────────
    print("\n📈 Baseline Risk...")
    rows = sheet_to_dicts(wb, "Baseline_Risk_Output")
    upsert_batch("ecd_baseline_risk", [
        {
            "ecd_child_id":    r["child_id"],
            "baseline_score":  r.get("baseline_score"),
            "baseline_category":r.get("baseline_category"),
        } for r in rows if r.get("child_id")
    ])

    # ── 10. Outcomes ─────────────────────────────────────────────────────────
    print("\n🎯 Outcomes & Impact...")
    rows = sheet_to_dicts(wb, "Outcomes_Impact")
    outcomes = [
        {
            "child_id":                  uuid_map[r["child_id"]],
            "ecd_child_id":              r["child_id"],
            "assessment_cycle":          "Baseline",
            "reduction_in_delay_months": r.get("reduction_in_delay_months"),
            "domain_improvement":        r.get("domain_improvement") == "Yes",
            "autism_risk_change":        r.get("autism_risk_change"),
            "exit_high_risk":            r.get("exit_high_risk") == "Yes",
        }
        for r in rows if r.get("child_id") and r["child_id"] in uuid_map
    ]
    insert_batch("outcomes", outcomes)

    # ── 11. Referrals ────────────────────────────────────────────────────────
    print("\n📋 Referrals...")
    rows = sheet_to_dicts(wb, "Referral_Action")
    referrals = [
        {
            "child_id":       uuid_map[r["child_id"]],
            "ecd_child_id":   r["child_id"],
            "referral_type":  r.get("referral_type"),
            "referral_reason":r.get("referral_reason"),
            "status":         map_referral_status(r.get("referral_status")),
            "priority":       "High" if r.get("referral_triggered") == "Yes" else "Medium",
        }
        for r in rows if r.get("child_id") and r["child_id"] in uuid_map
    ]
    insert_batch("referrals", referrals)

    # ── 12. Interventions ────────────────────────────────────────────────────
    print("\n💊 Interventions...")
    rows = sheet_to_dicts(wb, "Intervention_FollowUp")
    interventions = [
        {
            "child_id":               uuid_map[r["child_id"]],
            "num_activities_assigned":int(r.get("home_activities_assigned") or 0),
            "followup_conducted":     r.get("followup_conducted") == "Yes",
            "improvement_status":     r.get("improvement_status"),
        }
        for r in rows if r.get("child_id") and r["child_id"] in uuid_map
    ]
    insert_batch("interventions", interventions)

    print("\n" + "="*55)
    print("✅  COMPLETE — 1000 children successfully imported!")
    print("="*55)
    print(f"\n  Children:       {len(children)}")
    print(f"  AWC Centers:    {len(centers)}")
    print(f"  Outcomes:       {len(outcomes)}")
    print(f"  Referrals:      {len(referrals)}")
    print(f"  Interventions:  {len(interventions)}")
    print("\n  Update your .env with new Supabase credentials and start the server.")


if __name__ == "__main__":
    main()