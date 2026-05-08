/**
 * CDPO Dashboard — Role-Based
 * ============================
 * CDPO:       sees only their district, header shows district name
 * Supervisor: sees all districts, header shows "Andhra Pradesh"
 */

import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, LineChart, Line, Legend,
} from "recharts";
import {
  Users, TrendingUp, TrendingDown, AlertTriangle, CheckCircle, MapPin,
  Activity, Heart, Brain, RefreshCw, Award, Zap, ChevronRight, LogOut,
  Upload, Clock, ShieldCheck, XCircle, Wifi,
} from "lucide-react";
import { getAuthSession, clearAuthSession } from "@/lib/auth";

// ── Colors ────────────────────────────────────────────────────────────────
const COLORS = {
  high:    "#EF4444",
  medium:  "#F59E0B",
  low:     "#10B981",
  primary: "#6366F1",
  accent:  "#8B5CF6",
  teal:    "#14B8A6",
};
const PIE_COLORS = [COLORS.high, COLORS.medium, COLORS.low];
const DOMAIN_COLORS: Record<string, string> = {
  "Gross Motor": "#6366F1", "Fine Motor": "#8B5CF6",
  "Language": "#EF4444",   "Cognitive": "#F59E0B", "Social-Emotional": "#10B981",
};

// ── Types ─────────────────────────────────────────────────────────────────
interface Overview {
  total_children: number;
  district_scope: string;
  risk_distribution: { High: number; Medium: number; Low: number };
  high_risk_percent: number;
  medium_risk_percent: number;
  low_risk_percent: number;
  screening_activity: {
    total_live_screenings: number;
    screened_this_month: number;
    unscreened_children: number;
    screening_completion_pct: number;
  };
  outcomes: {
    exited_high_risk: number; exit_rate_percent: number;
    avg_delay_reduction_months: number; domain_improved_count: number;
  };
  referrals: { total_triggered: number; completed: number; completion_rate: number };
  nutrition_high_risk: number;
  autism_high_risk: number;
}
interface DistrictStat {
  district: string; total_children: number;
  high_risk: number; medium_risk: number; low_risk: number; pending_followups: number;
  high_risk_count?: number; medium_risk_count?: number; low_risk_count?: number;
  exited_high_risk?: number; exit_rate_percent?: number; avg_delay_reduction?: number;
}
interface CenterStat {
  awc_code: number; mandal: string; district: string;
  total_children: number;
  total_screened: number;
  screened_last_30_days: number;
  never_screened: number;
  screening_completion_pct: number;
  live_high_risk: number;
  live_medium_risk: number;
  live_low_risk: number;
  pending_followups: number;
  ecd_baseline_high: number;
  last_screening_date: string | null;
}
interface ImpactMetrics {
  district_scope: string;
  summary: {
    total_high_risk: number; exited_high_risk: number; exit_rate_percent: number;
    avg_delay_reduction_months: number; domain_improved_count: number;
  };
  domain_delay_prevalence: { domain: string; code: string; count: number }[];
  referral_breakdown: { type: string; count: number }[];
  improvement_distribution: { status: string; count: number }[];
}
interface LiveImpactMetrics {
  district_scope: string;
  pilot_period: string;
  summary: {
    total_sessions: number;
    total_children_screened: number;
    multi_session_children: number;
    improved: number;
    deteriorated: number;
    stable: number;
    persistent_high_risk_count: number;
    intervention_effectiveness_rate: number;
    high_risk_starters: number;
    high_risk_improved: number;
  };
  weekly_trend: { week: string; High: number; Medium: number; Low: number; total: number }[];
  domain_trend: { week: string; speech: number; attention: number; hearing: number; expression: number }[];
  trajectory_details: {
    child_id: string; session_count: number;
    first_risk: string; latest_risk: string; trajectory: string;
    first_screened: string; latest_screened: string;
    domain_change: { speech: number; attention: number; hearing: number; expression: number };
  }[];
  persistent_high_risk: {
    child_id: string; session_count: number;
    awc_code: number; mandal: string; days_monitored: number;
  }[];
}
interface Alert {
  child_id: string; child_name?: string; age_months: number; gender: string;
  mandal: string; district: string; awc_code: number;
  referral_type: string; referral_reason: string;
  screened_at?: string; alert_source?: "live_screening" | "ecd_baseline";
}
interface DistrictDrillStat {
  district: string;
  total_children: number;
  high_risk: number;
  medium_risk: number;
  low_risk: number;
  pending_followups: number;
  center_count: number;
  mandal_count: number;
  low_risk_pct: number;
}
interface MandalDrillStat {
  district: string;
  mandal: string;
  total_children: number;
  high_risk: number;
  medium_risk: number;
  low_risk: number;
  pending_followups: number;
  center_count: number;
  low_risk_pct: number;
}
interface CenterChild {
  id: string;
  student_id?: string | null;
  ecd_child_id?: string | null;
  full_name: string;
  age_months: number;
  gender: string;
  awc_code?: number | null;
  last_screening_date?: string | null;
  last_risk_level?: string | null;
  last_score?: number | null;
}

function aggregateMandalsForDistrict(
  centerRows: CenterStat[],
  districtName: string
): MandalDrillStat[] {
  const mandalMap = new Map<string, Omit<MandalDrillStat, "low_risk_pct">>();

  centerRows
    .filter((center) => normalizeDistrict(center.district) === districtName)
    .forEach((center) => {
      const mandalName = normalizeMandal(center.mandal);
      const row = mandalMap.get(mandalName) ?? {
        district: districtName,
        mandal: mandalName,
        total_children: 0,
        high_risk: 0,
        medium_risk: 0,
        low_risk: 0,
        pending_followups: 0,
        center_count: 0,
      };

      row.total_children += center.total_children || 0;
      row.high_risk += center.live_high_risk || 0;
      row.medium_risk += center.live_medium_risk || 0;
      row.low_risk += center.live_low_risk || 0;
      row.pending_followups += center.pending_followups || 0;
      row.center_count += 1;
      mandalMap.set(mandalName, row);
    });

  return [...mandalMap.values()]
    .map((mandal) => {
      const totalRisk = mandal.high_risk + mandal.medium_risk + mandal.low_risk;
      return { ...mandal, low_risk_pct: percentage(mandal.low_risk, totalRisk) };
    })
    .sort((a, b) => b.high_risk - a.high_risk || a.mandal.localeCompare(b.mandal));
}

// ── API ───────────────────────────────────────────────────────────────────
const BASE = "http://localhost:8000";
const STATE_NAME = "Andhra Pradesh";
const UNKNOWN_DISTRICT = "Unknown District";
const UNKNOWN_MANDAL = "Unknown Mandal";

const normalizeDistrict = (district?: string | null) =>
  (district || "").trim() || UNKNOWN_DISTRICT;
const normalizeMandal = (mandal?: string | null) =>
  (mandal || "").trim() || UNKNOWN_MANDAL;
const percentage = (value: number, total: number) => (total > 0 ? (value / total) * 100 : 0);
const getRiskMeta = (risk?: string | null) => {
  const raw = (risk || "").trim().toUpperCase();
  if (raw === "HIGH_RISK") return { label: "High Risk", classes: "bg-red-100 text-red-700" };
  if (raw === "MEDIUM_RISK") return { label: "Medium Risk", classes: "bg-amber-100 text-amber-700" };
  if (raw === "LOW_RISK") return { label: "Low Risk", classes: "bg-emerald-100 text-emerald-700" };
  return { label: "Not Screened", classes: "bg-gray-100 text-gray-600" };
};

async function fetchJSON(path: string) {
  const cacheBustedPath = `${path}${path.includes("?") ? "&" : "?"}_ts=${Date.now()}`;
  const res = await fetch(`${BASE}${cacheBustedPath}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`API ${res.status}`);
  return res.json();
}

// Safe fetch — returns null instead of throwing, so one failure doesn't kill everything
async function fetchSafe(path: string): Promise<any> {
  try { return await fetchJSON(path); }
  catch (e) { console.warn(`[CDPO] non-fatal fetch error for ${path}:`, e); return null; }
}

// ── Sub-components ─────────────────────────────────────────────────────────
function KpiCard({ icon: Icon, label, value, sub, color, onClick }: {
  icon: any; label: string; value: string | number;
  sub?: string; color: string; onClick?: () => void;
}) {
  return (
    <div
      onClick={onClick}
      className={`bg-white rounded-2xl p-5 shadow-sm border border-gray-100 ${onClick ? "cursor-pointer hover:shadow-md transition-shadow" : ""}`}
    >
      <div className="flex items-start justify-between mb-3">
        <div className="p-2.5 rounded-xl" style={{ backgroundColor: `${color}18` }}>
          <Icon className="w-5 h-5" style={{ color }} />
        </div>
        {onClick && <ChevronRight className="w-4 h-4 text-gray-400 mt-1" />}
      </div>
      <div className="text-2xl font-bold text-gray-900 mb-0.5">{value}</div>
      <div className="text-sm text-gray-500">{label}</div>
      {sub && <div className="text-xs mt-1 font-medium" style={{ color }}>{sub}</div>}
    </div>
  );
}

function SectionHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mb-4">
      <h2 className="text-lg font-bold text-gray-900">{title}</h2>
      {subtitle && <p className="text-sm text-gray-500 mt-0.5">{subtitle}</p>}
    </div>
  );
}

// ── Main ──────────────────────────────────────────────────────────────────
export default function CDPODashboard() {
  const navigate  = useNavigate();
  const session   = getAuthSession();
  const role      = session?.role ?? "cdpo";
  const isSupervisor = role === "supervisor";

  const districtFilter = (!isSupervisor && session?.district)
    ? `?district=${encodeURIComponent(session.district)}`
    : "";

  const scopeLabel = isSupervisor
    ? "Andhra Pradesh — All Districts"
    : `${session?.district ?? ""} District`;

  const [loading, setLoading]         = useState(true);
  const [overview, setOverview]       = useState<Overview | null>(null);
  const [districts, setDistricts]     = useState<DistrictStat[]>([]);
  const [impact, setImpact]           = useState<ImpactMetrics | null>(null);
  const [liveImpact, setLiveImpact]   = useState<LiveImpactMetrics | null>(null);
  const [alerts, setAlerts]           = useState<Alert[]>([]);
  const [activeTab, setActiveTab]     = useState<"overview"|"districts"|"centers"|"impact"|"alerts"|"icds">("overview");
  const [centers, setCenters]         = useState<CenterStat[]>([]);
  const [selectedDistrict, setSelectedDistrict] = useState<string | null>(
    !isSupervisor && session?.district ? normalizeDistrict(session.district) : null
  );
  const [selectedMandal, setSelectedMandal]     = useState<string | null>(null);
  const [selectedCenter, setSelectedCenter]     = useState<number | null>(null);
  const [centerChildren, setCenterChildren]     = useState<CenterChild[]>([]);
  const [centerChildrenLoading, setCenterChildrenLoading] = useState(false);
  const [lastRefresh, setLastRefresh] = useState(new Date());

  // ICDS sync state
  const [icdsStatus, setIcdsStatus]         = useState<any>(null);
  const [icdsLog, setIcdsLog]               = useState<any[]>([]);
  const [syncLoading, setSyncLoading]       = useState(false);
  const [lastSyncResult, setLastSyncResult] = useState<any>(null);

  const load = async () => {
    setLoading(true);
    try {
      // ── Load each endpoint independently so one failure doesn't crash all ──
      const [ov, ds, ct, im, al, li] = await Promise.all([
        fetchSafe(`/api/cdpo/overview${districtFilter}`),
        fetchSafe(`/api/cdpo/district-stats${districtFilter}`),
        fetchSafe(`/api/cdpo/center-performance${districtFilter}`),
        fetchSafe(`/api/cdpo/impact-metrics${districtFilter}`),
        fetchSafe(`/api/cdpo/alerts${districtFilter ? districtFilter + "&limit=20" : "?limit=20"}`),
        fetchSafe(`/api/cdpo/live-impact-metrics${districtFilter}`),
      ]);

      if (ov) setOverview(ov);
      if (ds) setDistricts((ds.districts || []).map((d: any) => ({
        ...d,
        high_risk:         d.high_risk        ?? d.high_risk_count   ?? 0,
        medium_risk:       d.medium_risk       ?? d.medium_risk_count ?? 0,
        low_risk:          d.low_risk          ?? d.low_risk_count    ?? 0,
        pending_followups: d.pending_followups ?? 0,
        total_children:    d.total_children    ?? 0,
      })));
      if (ct) setCenters(ct.centers || []);
      if (im) setImpact(im);
      if (al) setAlerts(al.alerts || []);
      if (li) setLiveImpact(li);
      setLastRefresh(new Date());

      // ICDS sync status — non-blocking, independent
      const icdsDistrict = (!isSupervisor && session?.district)
        ? `?district=${encodeURIComponent(session.district)}`
        : "";
      const [icdsS, icdsL] = await Promise.all([
        fetchSafe(`/api/icds/sync-status${icdsDistrict}`),
        fetchSafe(`/api/icds/sync-log${icdsDistrict ? icdsDistrict + "&limit=10" : "?limit=10"}`),
      ]);
      if (icdsS) setIcdsStatus(icdsS);
      if (icdsL) setIcdsLog(icdsL.logs || []);

    } catch (e) {
      console.error("CDPO load error:", e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const handleLogout = () => {
    clearAuthSession();
    navigate("/", { replace: true });
  };

  const triggerSync = async () => {
    setSyncLoading(true);
    setLastSyncResult(null);
    try {
      const body = {
        district:        isSupervisor ? null : session?.district,
        triggered_by:    `${role}_dashboard`,
        include_pending: true,
      };
      const res  = await fetch(`${BASE}/api/icds/sync`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      setLastSyncResult(data);
      const icdsDistrict = (!isSupervisor && session?.district)
        ? `?district=${encodeURIComponent(session.district)}`
        : "";
      const [icdsS, icdsL] = await Promise.all([
        fetchSafe(`/api/icds/sync-status${icdsDistrict}`),
        fetchSafe(`/api/icds/sync-log${icdsDistrict ? icdsDistrict + "&limit=10" : "?limit=10"}`),
      ]);
      if (icdsS) setIcdsStatus(icdsS);
      if (icdsL) setIcdsLog(icdsL.logs || []);
    } catch (e) {
      setLastSyncResult({ status: "error", message: String(e) });
    } finally {
      setSyncLoading(false);
    }
  };

  const riskPieData = overview ? [
    { name: "High Risk",   value: overview.risk_distribution.High },
    { name: "Medium Risk", value: overview.risk_distribution.Medium },
    { name: "Low Risk",    value: overview.risk_distribution.Low },
  ] : [];

  const districtDrillData = useMemo<DistrictDrillStat[]>(() => {
    if (!centers.length) {
      return [...districts]
        .map((d) => {
          const highRisk = d.high_risk || 0;
          const mediumRisk = d.medium_risk || 0;
          const lowRisk = d.low_risk || 0;
          const totalRisk = highRisk + mediumRisk + lowRisk;
          return {
            district: normalizeDistrict(d.district),
            total_children: d.total_children || 0,
            high_risk: highRisk,
            medium_risk: mediumRisk,
            low_risk: lowRisk,
            pending_followups: d.pending_followups || 0,
            center_count: 0,
            mandal_count: 0,
            low_risk_pct: percentage(lowRisk, totalRisk),
          };
        })
        .sort((a, b) => b.high_risk - a.high_risk || a.district.localeCompare(b.district));
    }

    type MutableDistrict = Omit<DistrictDrillStat, "mandal_count" | "low_risk_pct"> & { mandals: Set<string> };
    const districtMap = new Map<string, MutableDistrict>();
    centers.forEach((c) => {
      const districtName = normalizeDistrict(c.district);
      const mandalName = normalizeMandal(c.mandal);
      const row = districtMap.get(districtName) ?? {
        district: districtName,
        total_children: 0,
        high_risk: 0,
        medium_risk: 0,
        low_risk: 0,
        pending_followups: 0,
        center_count: 0,
        mandals: new Set<string>(),
      };

      row.total_children += c.total_children || 0;
      row.high_risk += c.live_high_risk || 0;
      row.medium_risk += c.live_medium_risk || 0;
      row.low_risk += c.live_low_risk || 0;
      row.pending_followups += c.pending_followups || 0;
      row.center_count += 1;
      row.mandals.add(mandalName);
      districtMap.set(districtName, row);
    });

    return [...districtMap.values()]
      .map((d) => {
        const totalRisk = d.high_risk + d.medium_risk + d.low_risk;
        return {
          district: d.district,
          total_children: d.total_children,
          high_risk: d.high_risk,
          medium_risk: d.medium_risk,
          low_risk: d.low_risk,
          pending_followups: d.pending_followups,
          center_count: d.center_count,
          mandal_count: d.mandals.size,
          low_risk_pct: percentage(d.low_risk, totalRisk),
        };
      })
      .sort((a, b) => b.high_risk - a.high_risk || a.district.localeCompare(b.district));
  }, [centers, districts]);

  const mandalDrillData = useMemo<MandalDrillStat[]>(() => {
    if (!selectedDistrict) return [];
    return aggregateMandalsForDistrict(centers, selectedDistrict);
  }, [centers, selectedDistrict]);

  const centerDrillData = useMemo(() => {
    if (!selectedDistrict || !selectedMandal) return [];
    return centers
      .filter((c) =>
        normalizeDistrict(c.district) === selectedDistrict &&
        normalizeMandal(c.mandal) === selectedMandal
      )
      .sort(
        (a, b) =>
          (b.live_high_risk || 0) - (a.live_high_risk || 0) ||
          (a.awc_code || 0) - (b.awc_code || 0)
      );
  }, [centers, selectedDistrict, selectedMandal]);

  const selectedCenterSummary = useMemo(
    () => centerDrillData.find((c) => c.awc_code === selectedCenter) || null,
    [centerDrillData, selectedCenter]
  );

  const highestRiskDistrict = districtDrillData[0] || null;

  const bestPerformingDistrict = useMemo(() => {
    return [...districtDrillData]
      .filter((district) => district.high_risk + district.medium_risk + district.low_risk > 0)
      .sort(
        (a, b) =>
          b.low_risk_pct - a.low_risk_pct ||
          b.total_children - a.total_children ||
          a.district.localeCompare(b.district)
      )[0] || null;
  }, [districtDrillData]);

  const rankingDistrictForMandal = useMemo(() => {
    if (selectedDistrict) return selectedDistrict;
    if (isSupervisor) return null;
    return districtDrillData[0]?.district || null;
  }, [selectedDistrict, isSupervisor, districtDrillData]);

  const rankingMandalData = useMemo(() => {
    if (!rankingDistrictForMandal) return [];
    return aggregateMandalsForDistrict(centers, rankingDistrictForMandal);
  }, [centers, rankingDistrictForMandal]);

  const highestRiskMandal = rankingMandalData[0] || null;

  const bestPerformingMandal = useMemo(() => {
    return [...rankingMandalData]
      .filter((mandal) => mandal.high_risk + mandal.medium_risk + mandal.low_risk > 0)
      .sort(
        (a, b) =>
          b.low_risk_pct - a.low_risk_pct ||
          b.total_children - a.total_children ||
          a.mandal.localeCompare(b.mandal)
      )[0] || null;
  }, [rankingMandalData]);

  useEffect(() => {
    if (!selectedDistrict) return;
    if (!districtDrillData.some((d) => d.district === selectedDistrict)) {
      setSelectedDistrict(null);
      setSelectedMandal(null);
      setSelectedCenter(null);
    }
  }, [districtDrillData, selectedDistrict]);

  useEffect(() => {
    if (isSupervisor || selectedDistrict || districtDrillData.length === 0) return;
    const preferredDistrict = session?.district ? normalizeDistrict(session.district) : districtDrillData[0].district;
    const resolvedDistrict =
      districtDrillData.find((d) => d.district === preferredDistrict)?.district ||
      districtDrillData[0].district;
    setSelectedDistrict(resolvedDistrict);
  }, [isSupervisor, selectedDistrict, districtDrillData, session?.district]);

  useEffect(() => {
    if (!selectedDistrict || !selectedMandal) return;
    if (!mandalDrillData.some((m) => m.mandal === selectedMandal)) {
      setSelectedMandal(null);
      setSelectedCenter(null);
    }
  }, [selectedDistrict, selectedMandal, mandalDrillData]);

  useEffect(() => {
    if (!selectedCenter) return;
    if (!centerDrillData.some((c) => c.awc_code === selectedCenter)) {
      setSelectedCenter(null);
    }
  }, [centerDrillData, selectedCenter]);

  useEffect(() => {
    if (!selectedCenter) {
      setCenterChildren([]);
      setCenterChildrenLoading(false);
      return;
    }

    let active = true;
    const loadCenterChildren = async () => {
      setCenterChildrenLoading(true);
      const response = await fetchSafe(`/api/children?awc_code=${selectedCenter}&include_last_screening=true`);
      if (!active) return;
      setCenterChildren(response?.children || []);
      setCenterChildrenLoading(false);
    };

    loadCenterChildren();
    return () => { active = false; };
  }, [selectedCenter]);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="w-12 h-12 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-gray-500 text-sm">Loading {scopeLabel}...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">

      {/* Header */}
      <div className="bg-gradient-to-r from-indigo-600 to-purple-600 text-white">
        <div className="mx-auto w-full max-w-6xl px-4 sm:px-6 lg:px-8 pt-8 pb-6">
          <div className="flex items-start justify-between mb-1">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <span className="text-indigo-200 text-xs uppercase tracking-widest">
                  {isSupervisor ? "Supervisor Dashboard" : "CDPO Dashboard"}
                </span>
                <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${
                  isSupervisor ? "bg-yellow-400 text-yellow-900" : "bg-indigo-300 text-indigo-900"
                }`}>
                  {isSupervisor ? "Supervisor" : "CDPO"}
                </span>
              </div>
              <h1 className="text-2xl font-bold">Baal Vikas Analytics</h1>
              <p className="text-indigo-200 text-sm mt-1">{scopeLabel}</p>
              {session?.full_name && (
                <p className="text-indigo-300 text-xs mt-0.5">{session.full_name}</p>
              )}
            </div>
            <div className="flex gap-2">
              <button onClick={load} className="p-2 bg-white/20 rounded-xl hover:bg-white/30 transition-colors">
                <RefreshCw className="w-5 h-5" />
              </button>
              <button onClick={handleLogout} className="p-2 bg-white/20 rounded-xl hover:bg-white/30 transition-colors">
                <LogOut className="w-5 h-5" />
              </button>
            </div>
          </div>
          <p className="text-indigo-300 text-xs mt-3">Last updated: {lastRefresh.toLocaleTimeString()}</p>
        </div>
      </div>

      {/* Tabs */}
      <div className="bg-white border-b border-gray-200 sticky top-0 z-10">
        <div className="mx-auto w-full max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="flex gap-1 overflow-x-auto">
            {(["overview", "districts", "centers", "impact", "alerts", "icds"] as const).map(tab => (
              <button
                key={tab}
                onClick={() => setActiveTab(tab)}
                className={`px-4 py-3 text-sm font-medium capitalize whitespace-nowrap border-b-2 transition-colors ${
                  activeTab === tab
                    ? "border-indigo-500 text-indigo-600"
                    : "border-transparent text-gray-500 hover:text-gray-700"
                }`}
              >
                {tab === "districts"
                  ? (isSupervisor ? "districts" : "mandals")
                  : tab === "icds"
                    ? "📡 ICDS"
                    : tab}
                {tab === "alerts" && alerts.length > 0 && (
                  <span className="ml-1.5 bg-red-500 text-white text-xs rounded-full px-1.5 py-0.5">
                    {alerts.length}
                  </span>
                )}
                {tab === "icds" && (icdsStatus?.pending_count ?? 0) > 0 && (
                  <span className="ml-1.5 bg-orange-400 text-white text-xs rounded-full px-1.5 py-0.5">
                    {icdsStatus.pending_count}
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="mx-auto w-full max-w-6xl px-4 sm:px-6 lg:px-8 py-5 space-y-6">

        {/* ── OVERVIEW TAB ── */}
        {activeTab === "overview" && overview && (
          <>
            <div className="grid grid-cols-2 gap-3">
              <KpiCard icon={Users} label="Total Children"
                value={overview.total_children.toLocaleString()} color={COLORS.primary} />
              <KpiCard icon={Activity} label="Live Screenings"
                value={overview.screening_activity.total_live_screenings}
                sub={`${overview.screening_activity.screening_completion_pct}% completed`}
                color={COLORS.teal} />
            </div>

            <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
              <SectionHeader
                title="Risk Distribution"
                subtitle={`${overview.total_children.toLocaleString()} children — ${overview.district_scope} (live + ECD baseline)`}
              />
              <div className="flex items-center gap-4 mb-4">
                <ResponsiveContainer width="50%" height={160}>
                  <PieChart>
                    <Pie data={riskPieData} cx="50%" cy="50%" innerRadius={45} outerRadius={70} dataKey="value">
                      {riskPieData.map((_, i) => <Cell key={i} fill={PIE_COLORS[i]} />)}
                    </Pie>
                  </PieChart>
                </ResponsiveContainer>
                <div className="flex-1 space-y-3">
                  {riskPieData.map((item, i) => (
                    <div key={i} className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div className="w-3 h-3 rounded-full" style={{ backgroundColor: PIE_COLORS[i] }} />
                        <span className="text-sm text-gray-600">{item.name}</span>
                      </div>
                      <div className="text-right">
                        <span className="text-sm font-bold text-gray-900">{item.value}</span>
                        <span className="text-xs text-gray-400 ml-1">
                          ({overview.total_children > 0 ? Math.round(item.value / overview.total_children * 100) : 0}%)
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
              <div className="flex rounded-full overflow-hidden h-3">
                <div style={{ width: `${overview.high_risk_percent}%`, backgroundColor: COLORS.high }} />
                <div style={{ width: `${overview.medium_risk_percent}%`, backgroundColor: COLORS.medium }} />
                <div style={{ flex: 1, backgroundColor: COLORS.low }} />
              </div>
              <div className="flex gap-3 mt-2 text-xs text-gray-500">
                <span><span className="inline-block w-2 h-2 rounded-full bg-red-500 mr-1" />{overview.high_risk_percent}% High</span>
                <span><span className="inline-block w-2 h-2 rounded-full bg-amber-400 mr-1" />{overview.medium_risk_percent}% Medium</span>
                <span><span className="inline-block w-2 h-2 rounded-full bg-emerald-500 mr-1" />{overview.low_risk_percent}% Low</span>
              </div>
            </div>

            <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
              <SectionHeader title="Screening Activity" subtitle="Live video screening coverage" />
              <div className="grid grid-cols-2 gap-3">
                <div className="bg-teal-50 rounded-xl p-3 text-center">
                  <p className="text-2xl font-bold text-teal-700">{overview.screening_activity.screened_this_month}</p>
                  <p className="text-xs text-teal-600 mt-0.5">Screened This Month</p>
                </div>
                <div className="bg-orange-50 rounded-xl p-3 text-center">
                  <p className="text-2xl font-bold text-orange-700">{overview.screening_activity.unscreened_children}</p>
                  <p className="text-xs text-orange-600 mt-0.5">Never Screened</p>
                </div>
              </div>
              <div className="mt-4">
                <div className="flex justify-between text-xs text-gray-500 mb-1">
                  <span>Screening Coverage</span>
                  <span className="font-semibold">{overview.screening_activity.screening_completion_pct}%</span>
                </div>
                <div className="w-full bg-gray-100 rounded-full h-2.5">
                  <div className="h-2.5 rounded-full transition-all"
                    style={{ width: `${overview.screening_activity.screening_completion_pct}%`, backgroundColor: COLORS.teal }} />
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <KpiCard icon={AlertTriangle} label="High Risk"
                value={overview.risk_distribution.High}
                sub={`${overview.high_risk_percent}% of total`} color={COLORS.high} />
              <KpiCard icon={Activity} label="Medium Risk"
                value={overview.risk_distribution.Medium}
                sub={`${overview.medium_risk_percent}% of total`} color={COLORS.medium} />
              <KpiCard icon={CheckCircle} label="Low Risk"
                value={overview.risk_distribution.Low}
                sub={`${overview.low_risk_percent}% of total`} color={COLORS.low} />
              <KpiCard icon={TrendingUp} label="Screened This Month"
                value={overview.screening_activity.screened_this_month}
                sub="live screenings" color={COLORS.teal} />
            </div>
          </>
        )}

        {/* ── DISTRICTS TAB ── */}
        {activeTab === "districts" && (
          <>
            <SectionHeader
              title="Hierarchy Explorer"
              subtitle={isSupervisor ? "State -> District -> Mandal -> Center" : "District -> Mandal -> Center"}
            />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="bg-red-50 border border-red-100 rounded-2xl p-4">
                <p className="text-xs uppercase tracking-wide text-red-600 font-semibold mb-1">
                  {isSupervisor ? "\u{1F534} Highest Risk District" : "\u{1F534} Highest Risk Mandal"}
                </p>
                {isSupervisor ? (
                  highestRiskDistrict ? (
                    <>
                      <p className="text-lg font-bold text-red-700">{highestRiskDistrict.district}</p>
                      <p className="text-xs text-red-700 mt-0.5">
                        {highestRiskDistrict.high_risk} high risk | {highestRiskDistrict.total_children} children
                      </p>
                    </>
                  ) : (
                    <p className="text-sm text-red-700">No district risk data available.</p>
                  )
                ) : (
                  highestRiskMandal ? (
                    <>
                      <p className="text-lg font-bold text-red-700">{highestRiskMandal.mandal}</p>
                      <p className="text-xs text-red-700 mt-0.5">
                        {highestRiskMandal.high_risk} high risk | {highestRiskMandal.center_count} centers | {highestRiskMandal.total_children} children
                      </p>
                    </>
                  ) : (
                    <p className="text-sm text-red-700">No mandal risk data available.</p>
                  )
                )}
              </div>
              <div className="bg-green-50 border border-green-100 rounded-2xl p-4">
                <p className="text-xs uppercase tracking-wide text-green-600 font-semibold mb-1">
                  {isSupervisor ? "\u{1F7E2} Best Performing District" : "\u{1F7E2} Best Performing Mandal"}
                </p>
                {isSupervisor ? (
                  bestPerformingDistrict ? (
                    <>
                      <p className="text-lg font-bold text-green-700">{bestPerformingDistrict.district}</p>
                      <p className="text-xs text-green-700 mt-0.5">
                        {bestPerformingDistrict.low_risk_pct.toFixed(1)}% low risk | {bestPerformingDistrict.low_risk} low risk | {bestPerformingDistrict.total_children} children
                      </p>
                    </>
                  ) : (
                    <p className="text-sm text-green-700">No district performance data available.</p>
                  )
                ) : (
                  bestPerformingMandal ? (
                    <>
                      <p className="text-lg font-bold text-green-700">{bestPerformingMandal.mandal}</p>
                      <p className="text-xs text-green-700 mt-0.5">
                        {bestPerformingMandal.low_risk_pct.toFixed(1)}% low risk | {bestPerformingMandal.center_count} centers | {bestPerformingMandal.district}
                      </p>
                    </>
                  ) : (
                    <p className="text-sm text-green-700">No mandal performance data available.</p>
                  )
                )}
              </div>
            </div>

            <div className="bg-white rounded-2xl p-4 shadow-sm border border-gray-100">
              <div className="flex items-center gap-2 text-sm text-gray-500 flex-wrap">
                {isSupervisor ? (
                  <button
                    onClick={() => {
                      setSelectedDistrict(null);
                      setSelectedMandal(null);
                      setSelectedCenter(null);
                    }}
                    className={`font-semibold transition-colors ${
                      !selectedDistrict ? "text-indigo-600" : "text-gray-600 hover:text-indigo-600"
                    }`}
                  >
                    {STATE_NAME}
                  </button>
                ) : (
                  <button
                    onClick={() => {
                      setSelectedMandal(null);
                      setSelectedCenter(null);
                    }}
                    className={`font-semibold transition-colors ${
                      !selectedMandal && !selectedCenter ? "text-indigo-600" : "text-gray-600 hover:text-indigo-600"
                    }`}
                  >
                    {selectedDistrict || normalizeDistrict(session?.district)}
                  </button>
                )}
                {isSupervisor && selectedDistrict && (
                  <>
                    <ChevronRight className="w-4 h-4 text-gray-400" />
                    <button
                      onClick={() => {
                        setSelectedMandal(null);
                        setSelectedCenter(null);
                      }}
                      className={`font-semibold transition-colors ${
                        !selectedMandal && !selectedCenter ? "text-indigo-600" : "text-gray-600 hover:text-indigo-600"
                      }`}
                    >
                      {selectedDistrict}
                    </button>
                  </>
                )}
                {selectedMandal && (
                  <>
                    <ChevronRight className="w-4 h-4 text-gray-400" />
                    {selectedCenter ? (
                      <button
                        onClick={() => setSelectedCenter(null)}
                        className="font-semibold text-gray-600 hover:text-indigo-600 transition-colors"
                      >
                        {selectedMandal}
                      </button>
                    ) : (
                      <span className="font-semibold text-indigo-600">{selectedMandal}</span>
                    )}
                  </>
                )}
                {selectedCenter && (
                  <>
                    <ChevronRight className="w-4 h-4 text-gray-400" />
                    <span className="font-semibold text-indigo-600">AWC {selectedCenter}</span>
                  </>
                )}
              </div>
            </div>

            {isSupervisor && !selectedDistrict ? (
              districtDrillData.length === 0 ? (
                <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                  <p className="text-gray-500">No district data available.</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {districtDrillData.map((d) => {
                    const totalRisk = d.high_risk + d.medium_risk + d.low_risk;
                    return (
                      <button
                        key={d.district}
                        onClick={() => {
                          setSelectedDistrict(d.district);
                          setSelectedMandal(null);
                          setSelectedCenter(null);
                        }}
                        className="w-full text-left bg-white rounded-2xl p-4 shadow-sm border border-gray-100 hover:border-indigo-200 hover:shadow-md transition-all"
                      >
                        <div className="flex items-start justify-between mb-3">
                          <div>
                            <p className="font-semibold text-gray-900">{d.district}</p>
                            <p className="text-xs text-gray-500">{d.mandal_count} mandals | {d.center_count} centers</p>
                          </div>
                          <div className="flex items-start gap-2">
                            <div className="text-right">
                              <p className="text-lg font-bold" style={{ color: COLORS.high }}>{d.high_risk}</p>
                              <p className="text-xs text-gray-500">high risk</p>
                            </div>
                            <ChevronRight className="w-4 h-4 text-gray-400 mt-1" />
                          </div>
                        </div>
                        <div className="flex gap-4 text-xs flex-wrap">
                          <div><span className="text-gray-400">Medium: </span><span className="font-semibold" style={{ color: COLORS.medium }}>{d.medium_risk}</span></div>
                          <div><span className="text-gray-400">Low: </span><span className="font-semibold" style={{ color: COLORS.low }}>{d.low_risk}</span></div>
                          <div><span className="text-gray-400">Low-risk %: </span><span className="font-semibold text-emerald-600">{d.low_risk_pct.toFixed(1)}%</span></div>
                          <div><span className="text-gray-400">Follow-ups: </span><span className="font-semibold">{d.pending_followups}</span></div>
                        </div>
                        {totalRisk > 0 && (
                          <div className="mt-3 flex rounded-full overflow-hidden h-2">
                            <div style={{ width: `${percentage(d.high_risk, totalRisk)}%`, backgroundColor: COLORS.high }} />
                            <div style={{ width: `${percentage(d.medium_risk, totalRisk)}%`, backgroundColor: COLORS.medium }} />
                            <div style={{ flex: 1, backgroundColor: COLORS.low }} />
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              )
            ) : !selectedMandal ? (
              mandalDrillData.length === 0 ? (
                <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                  <p className="text-gray-500">No mandal data available for {selectedDistrict}.</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {mandalDrillData.map((m) => {
                    const totalRisk = m.high_risk + m.medium_risk + m.low_risk;
                    return (
                      <button
                        key={`${m.district}-${m.mandal}`}
                        onClick={() => {
                          setSelectedMandal(m.mandal);
                          setSelectedCenter(null);
                        }}
                        className="w-full text-left bg-white rounded-2xl p-4 shadow-sm border border-gray-100 hover:border-indigo-200 hover:shadow-md transition-all"
                      >
                        <div className="flex items-start justify-between mb-3">
                          <div>
                            <p className="font-semibold text-gray-900">{m.mandal}</p>
                            <p className="text-xs text-gray-500">{m.center_count} centers | {m.total_children} children</p>
                          </div>
                          <div className="flex items-start gap-2">
                            <div className="text-right">
                              <p className="text-lg font-bold" style={{ color: COLORS.high }}>{m.high_risk}</p>
                              <p className="text-xs text-gray-500">high risk</p>
                            </div>
                            <ChevronRight className="w-4 h-4 text-gray-400 mt-1" />
                          </div>
                        </div>
                        <div className="flex gap-4 text-xs flex-wrap">
                          <div><span className="text-gray-400">Medium: </span><span className="font-semibold" style={{ color: COLORS.medium }}>{m.medium_risk}</span></div>
                          <div><span className="text-gray-400">Low: </span><span className="font-semibold" style={{ color: COLORS.low }}>{m.low_risk}</span></div>
                          <div><span className="text-gray-400">Low-risk %: </span><span className="font-semibold text-emerald-600">{m.low_risk_pct.toFixed(1)}%</span></div>
                          <div><span className="text-gray-400">Follow-ups: </span><span className="font-semibold">{m.pending_followups}</span></div>
                        </div>
                        {totalRisk > 0 && (
                          <div className="mt-3 flex rounded-full overflow-hidden h-2">
                            <div style={{ width: `${percentage(m.high_risk, totalRisk)}%`, backgroundColor: COLORS.high }} />
                            <div style={{ width: `${percentage(m.medium_risk, totalRisk)}%`, backgroundColor: COLORS.medium }} />
                            <div style={{ flex: 1, backgroundColor: COLORS.low }} />
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              )
            ) : !selectedCenter ? (
              centerDrillData.length === 0 ? (
                <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                  <p className="text-gray-500">No center data available for {selectedMandal}.</p>
                </div>
              ) : (
                <div className="space-y-3">
                  {centerDrillData.map((c, i) => {
                    const lastDate = c.last_screening_date
                      ? new Date(c.last_screening_date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "2-digit" })
                      : null;
                    const riskTotal = c.live_high_risk + c.live_medium_risk + c.live_low_risk;
                    const lowRiskPct = percentage(c.live_low_risk || 0, riskTotal);
                    return (
                      <button
                        key={`${c.awc_code}-${i}`}
                        onClick={() => setSelectedCenter(c.awc_code)}
                        className="w-full text-left bg-white rounded-2xl p-4 shadow-sm border border-gray-100 hover:border-indigo-200 hover:shadow-md transition-all"
                      >
                        <div className="flex items-start justify-between mb-3">
                          <div>
                            <p className="font-semibold text-gray-900">AWC {c.awc_code}</p>
                            <p className="text-xs text-gray-500">{normalizeMandal(c.mandal)}, {normalizeDistrict(c.district)}</p>
                            {lastDate && <p className="text-xs text-gray-400 mt-0.5">Last screened: {lastDate}</p>}
                          </div>
                          <div className="flex items-start gap-2">
                            <div className="text-right">
                              <p className="text-lg font-bold" style={{ color: COLORS.high }}>{c.live_high_risk}</p>
                              <p className="text-xs text-gray-500">high risk</p>
                            </div>
                            <ChevronRight className="w-4 h-4 text-gray-400 mt-1" />
                          </div>
                        </div>
                        <div className="flex gap-4 text-xs flex-wrap">
                          <div><span className="text-gray-400">Children: </span><span className="font-semibold">{c.total_children}</span></div>
                          <div><span className="text-gray-400">Screened (30d): </span><span className="font-semibold text-teal-700">{c.screened_last_30_days}</span></div>
                          <div><span className="text-gray-400">Low-risk %: </span><span className="font-semibold text-emerald-600">{lowRiskPct.toFixed(1)}%</span></div>
                          <div><span className="text-gray-400">Follow-ups: </span><span className="font-semibold">{c.pending_followups}</span></div>
                        </div>
                        {riskTotal > 0 && (
                          <div className="mt-3 flex rounded-full overflow-hidden h-2">
                            <div style={{ width: `${percentage(c.live_high_risk, riskTotal)}%`, backgroundColor: COLORS.high }} />
                            <div style={{ width: `${percentage(c.live_medium_risk, riskTotal)}%`, backgroundColor: COLORS.medium }} />
                            <div style={{ flex: 1, backgroundColor: COLORS.low }} />
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              )
            ) : (
              <>
                <div className="bg-white rounded-2xl p-4 shadow-sm border border-gray-100">
                  <p className="text-sm font-semibold text-gray-800">
                    AWC {selectedCenterSummary?.awc_code ?? selectedCenter} Children
                  </p>
                  <p className="text-xs text-gray-500 mt-0.5">
                    {centerChildrenLoading
                      ? "Loading children..."
                      : `${centerChildren.length} children registered`}
                  </p>
                </div>

                {centerChildrenLoading ? (
                  <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                    <div className="w-8 h-8 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
                    <p className="text-sm text-gray-500">Loading child details...</p>
                  </div>
                ) : centerChildren.length === 0 ? (
                  <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                    <p className="text-gray-500">No children found for AWC {selectedCenter}.</p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {centerChildren.map((child) => {
                      const risk = getRiskMeta(child.last_risk_level);
                      const screenedOn = child.last_screening_date
                        ? new Date(child.last_screening_date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "2-digit" })
                        : null;
                      const genderCode = (child.gender || "").toUpperCase();
                      const gender = genderCode === "M" ? "Boy" : genderCode === "F" ? "Girl" : "Child";
                      return (
                        <button
                          key={child.id}
                          onClick={() => navigate(`/children/${child.id}`)}
                          className="w-full text-left bg-white rounded-2xl p-4 shadow-sm border border-gray-100 hover:border-indigo-200 hover:shadow-md transition-all"
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div>
                              <p className="font-semibold text-gray-900">{child.full_name}</p>
                              <p className="text-xs text-gray-500 mt-0.5">
                                {gender} | {child.age_months}m
                                {child.student_id ? ` | ${child.student_id}` : ""}
                                {child.ecd_child_id ? ` | ${child.ecd_child_id}` : ""}
                              </p>
                              {screenedOn ? (
                                <p className="text-xs text-gray-400 mt-1">Last screened: {screenedOn}</p>
                              ) : (
                                <p className="text-xs text-gray-400 mt-1">Not screened yet</p>
                              )}
                            </div>
                            <div className="flex items-start gap-2">
                              <div className={`text-xs font-semibold px-2 py-1 rounded-full ${risk.classes}`}>
                                {risk.label}
                              </div>
                              <ChevronRight className="w-4 h-4 text-gray-400 mt-1" />
                            </div>
                          </div>
                          {child.last_score !== null && child.last_score !== undefined && (
                            <p className="text-xs text-gray-500 mt-2">
                              Last score: <span className="font-semibold text-gray-700">{child.last_score}</span>
                            </p>
                          )}
                        </button>
                      );
                    })}
                  </div>
                )}
              </>
            )}
          </>
        )}

        {activeTab === "centers" && (
          <>
            <SectionHeader title="AWC Center Performance" subtitle={`Anganwadi centers — ${scopeLabel}`} />
            {centers.length === 0 ? (
              <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                <p className="text-gray-500">No center data available.</p>
              </div>
            ) : (
              <>
                <div className="grid grid-cols-3 gap-3">
                  <div className="bg-white rounded-2xl p-4 shadow-sm border border-gray-100 text-center">
                    <p className="text-2xl font-bold text-gray-900">{centers.length}</p>
                    <p className="text-xs text-gray-500 mt-1">Total Centers</p>
                  </div>
                  <div className="bg-white rounded-2xl p-4 shadow-sm border border-gray-100 text-center">
                    <p className="text-2xl font-bold" style={{ color: COLORS.teal }}>
                      {centers.reduce((s, c) => s + (c.total_screened ?? (c.total_children - c.never_screened)), 0)}
                    </p>
                    <p className="text-xs text-gray-500 mt-1">Total Screened</p>
                  </div>
                  <div className="bg-white rounded-2xl p-4 shadow-sm border border-gray-100 text-center">
                    <p className="text-2xl font-bold" style={{ color: COLORS.high }}>
                      {centers.reduce((s, c) => s + (c.live_high_risk || 0), 0)}
                    </p>
                    <p className="text-xs text-gray-500 mt-1">Live High Risk</p>
                  </div>
                </div>

                {(() => {
                  const activeTop6 = [...centers]
                    .sort((a, b) => (b.screened_last_30_days || 0) - (a.screened_last_30_days || 0))
                    .slice(0, 6);
                  const hasActivity = activeTop6.some(c => (c.screened_last_30_days || 0) > 0);
                  return (
                    <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
                      <p className="text-sm font-semibold text-gray-700 mb-1">Most Active Centers (Last 30 Days)</p>
                      {!hasActivity ? (
                        <p className="text-sm text-gray-400 py-4 text-center">No screenings in last 30 days</p>
                      ) : (
                        <ResponsiveContainer width="100%" height={200}>
                          <BarChart data={activeTop6} layout="vertical" margin={{ left: 10 }}>
                            <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                            <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                            <YAxis type="category" dataKey="awc_code" width={55}
                              tick={{ fontSize: 10 }} tickFormatter={(v) => `AWC ${v}`} />
                            <Tooltip formatter={(val) => [val, "Screenings (30d)"]} />
                            <Bar dataKey="screened_last_30_days" fill={COLORS.teal} radius={[0,4,4,0]} name="Screened (30d)" />
                          </BarChart>
                        </ResponsiveContainer>
                      )}
                    </div>
                  );
                })()}

                <div className="space-y-3">
                  {centers.map((c, i) => {
                    const lastDate = c.last_screening_date
                      ? new Date(c.last_screening_date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "2-digit" })
                      : null;
                    const isInactive = !c.last_screening_date;
                    const coveragePct = c.screening_completion_pct ?? 0;
                    return (
                      <button
                        key={i}
                        type="button"
                        onClick={() => {
                          setSelectedDistrict(normalizeDistrict(c.district));
                          setSelectedMandal(normalizeMandal(c.mandal));
                          setSelectedCenter(c.awc_code);
                          setActiveTab("districts");
                        }}
                        className={`w-full text-left bg-white rounded-2xl p-4 shadow-sm border transition-all hover:shadow-md hover:border-indigo-200 ${
                          isInactive ? "border-orange-200 bg-orange-50/30" : "border-gray-100"
                        }`}
                      >
                        <div className="flex items-start justify-between mb-3">
                          <div>
                            <div className="flex items-center gap-2">
                              <p className="font-semibold text-gray-900">AWC {c.awc_code}</p>
                              {isInactive && (
                                <span className="text-xs bg-orange-100 text-orange-700 px-2 py-0.5 rounded-full font-medium">
                                  No screenings yet
                                </span>
                              )}
                            </div>
                            <p className="text-xs text-gray-500">{c.mandal}{c.district ? `, ${c.district}` : ""}</p>
                            {lastDate && <p className="text-xs text-gray-400 mt-0.5">Last screened: {lastDate}</p>}
                          </div>
                          <div className="text-right">
                            <p className="text-lg font-bold" style={{ color: COLORS.high }}>{c.live_high_risk}</p>
                            <p className="text-xs text-gray-500">high risk</p>
                          </div>
                        </div>
                        <div className="flex gap-3 text-xs mb-3 flex-wrap">
                          <div><span className="text-gray-400">Children: </span><span className="font-semibold">{c.total_children}</span></div>
                          <div><span className="text-gray-400">Screened (30d): </span><span className="font-semibold text-teal-700">{c.screened_last_30_days}</span></div>
                          <div><span className="text-gray-400">Never screened: </span><span className="font-semibold text-orange-700">{c.never_screened}</span></div>
                          <div><span className="text-gray-400">Pending follow-ups: </span>
                            <span className="font-semibold" style={{ color: COLORS.medium }}>{c.pending_followups}</span></div>
                        </div>
                        {(c.live_high_risk + c.live_medium_risk + c.live_low_risk) > 0 && (
                          <div className="mb-2">
                            <p className="text-xs text-gray-400 mb-1">Live risk distribution</p>
                            <div className="flex rounded-full overflow-hidden h-2">
                              <div style={{ width: `${c.live_high_risk / (c.live_high_risk + c.live_medium_risk + c.live_low_risk) * 100}%`, backgroundColor: COLORS.high }} />
                              <div style={{ width: `${c.live_medium_risk / (c.live_high_risk + c.live_medium_risk + c.live_low_risk) * 100}%`, backgroundColor: COLORS.medium }} />
                              <div style={{ flex: 1, backgroundColor: COLORS.low }} />
                            </div>
                            <div className="flex gap-3 mt-1 text-xs text-gray-400">
                              <span className="text-red-500">{c.live_high_risk} High</span>
                              <span className="text-amber-500">{c.live_medium_risk} Med</span>
                              <span className="text-emerald-500">{c.live_low_risk} Low</span>
                            </div>
                          </div>
                        )}
                        <div>
                          <div className="flex justify-between text-xs mb-1">
                            <span className="text-gray-400">Screening Coverage</span>
                            <span className="font-semibold">{coveragePct}%</span>
                          </div>
                          <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden">
                            <div className="h-full rounded-full" style={{
                              width: `${coveragePct}%`,
                              backgroundColor: coveragePct >= 70 ? COLORS.low : coveragePct >= 40 ? COLORS.medium : COLORS.high
                            }} />
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </>
            )}
          </>
        )}

        {/* ── IMPACT TAB ── */}
        {activeTab === "impact" && (
          <>
            <SectionHeader
              title="AI Screening Impact"
              subtitle={`Pilot: ${liveImpact?.pilot_period ?? ""} — ${liveImpact?.district_scope ?? ""}`}
            />
            {liveImpact ? (
              <>
                <div className="bg-white rounded-2xl p-4 shadow-sm border border-gray-100">
                  <p className="text-xs text-gray-500 mb-3 uppercase tracking-wide font-semibold">
                    Intervention Effectiveness
                  </p>
                  <div className="flex items-center gap-3">
                    <div className="text-4xl font-bold" style={{ color: COLORS.low }}>
                      {liveImpact.summary.intervention_effectiveness_rate}%
                    </div>
                    <div>
                      <p className="text-sm font-semibold text-gray-800">of HIGH_RISK children improved</p>
                      <p className="text-xs text-gray-500 mt-0.5">
                        {liveImpact.summary.high_risk_improved} of {liveImpact.summary.high_risk_starters} children
                        responded to activity plan interventions
                      </p>
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="bg-green-50 rounded-2xl p-4 border border-green-100">
                    <div className="flex items-center gap-2 mb-1">
                      <TrendingUp className="w-4 h-4 text-green-600" />
                      <span className="text-xs font-semibold text-green-700">Improved</span>
                    </div>
                    <div className="text-3xl font-bold text-green-600">{liveImpact.summary.improved}</div>
                    <div className="text-xs text-green-600 mt-1">risk level reduced</div>
                  </div>
                  <div className="bg-red-50 rounded-2xl p-4 border border-red-100">
                    <div className="flex items-center gap-2 mb-1">
                      <TrendingDown className="w-4 h-4 text-red-600" />
                      <span className="text-xs font-semibold text-red-700">Needs Attention</span>
                    </div>
                    <div className="text-3xl font-bold text-red-600">{liveImpact.summary.deteriorated}</div>
                    <div className="text-xs text-red-600 mt-1">risk level increased</div>
                  </div>
                  <div className="bg-gray-50 rounded-2xl p-4 border border-gray-100">
                    <div className="flex items-center gap-2 mb-1">
                      <Activity className="w-4 h-4 text-gray-500" />
                      <span className="text-xs font-semibold text-gray-600">Stable</span>
                    </div>
                    <div className="text-3xl font-bold text-gray-700">{liveImpact.summary.stable}</div>
                    <div className="text-xs text-gray-500 mt-1">no change in risk</div>
                  </div>
                  <div className="bg-orange-50 rounded-2xl p-4 border border-orange-100">
                    <div className="flex items-center gap-2 mb-1">
                      <AlertTriangle className="w-4 h-4 text-orange-600" />
                      <span className="text-xs font-semibold text-orange-700">Persistent High Risk</span>
                    </div>
                    <div className="text-3xl font-bold text-orange-600">{liveImpact.summary.persistent_high_risk_count}</div>
                    <div className="text-xs text-orange-600 mt-1">auto-escalated to CDPO</div>
                  </div>
                </div>

                <div className="bg-gradient-to-r from-indigo-500 to-purple-600 rounded-2xl p-4 text-white">
                  <div className="flex items-center gap-2 mb-3">
                    <Zap className="w-4 h-4" />
                    <span className="text-sm font-semibold">Pilot Summary</span>
                  </div>
                  <div className="grid grid-cols-3 gap-3 text-center">
                    <div>
                      <div className="text-2xl font-bold">{liveImpact.summary.total_sessions}</div>
                      <div className="text-indigo-200 text-xs mt-0.5">AI Screenings</div>
                    </div>
                    <div className="border-x border-white/20">
                      <div className="text-2xl font-bold">{liveImpact.summary.total_children_screened}</div>
                      <div className="text-indigo-200 text-xs mt-0.5">Children</div>
                    </div>
                    <div>
                      <div className="text-2xl font-bold">{liveImpact.summary.multi_session_children}</div>
                      <div className="text-indigo-200 text-xs mt-0.5">Re-screened</div>
                    </div>
                  </div>
                </div>

                {liveImpact.weekly_trend.length > 0 && (
                  <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
                    <p className="text-sm font-semibold text-gray-700 mb-1">Weekly Risk Trend</p>
                    <p className="text-xs text-gray-400 mb-4">Screenings per week by risk level</p>
                    <ResponsiveContainer width="100%" height={200}>
                      <LineChart data={liveImpact.weekly_trend}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="week" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Line type="monotone" dataKey="High"   stroke={COLORS.high}   strokeWidth={2} dot={{ r: 4 }} name="High Risk" />
                        <Line type="monotone" dataKey="Medium" stroke={COLORS.medium} strokeWidth={2} dot={{ r: 4 }} name="Medium Risk" />
                        <Line type="monotone" dataKey="Low"    stroke={COLORS.low}    strokeWidth={2} dot={{ r: 4 }} name="Low Risk" />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {liveImpact.domain_trend.length > 0 && (
                  <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
                    <p className="text-sm font-semibold text-gray-700 mb-1">Domain Score Trends</p>
                    <p className="text-xs text-gray-400 mb-4">Average AI scores per week (%)</p>
                    <ResponsiveContainer width="100%" height={200}>
                      <LineChart data={liveImpact.domain_trend}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="week" tick={{ fontSize: 11 }} />
                        <YAxis tick={{ fontSize: 11 }} domain={[0, 100]} />
                        <Tooltip />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Line type="monotone" dataKey="speech"     stroke="#6366F1" strokeWidth={2} dot={{ r: 3 }} name="Speech" />
                        <Line type="monotone" dataKey="attention"  stroke="#F59E0B" strokeWidth={2} dot={{ r: 3 }} name="Attention" />
                        <Line type="monotone" dataKey="hearing"    stroke="#14B8A6" strokeWidth={2} dot={{ r: 3 }} name="Hearing" />
                        <Line type="monotone" dataKey="expression" stroke="#8B5CF6" strokeWidth={2} dot={{ r: 3 }} name="Expression" />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {/* ── Predictive Early Warning ───────────────────────── */}
                {(() => {
                  const atRisk = liveImpact.trajectory_details.filter(t =>
                    t.latest_risk === "MEDIUM_RISK" &&
                    t.session_count >= 2 &&
                    (
                      (t.domain_change.attention !== undefined && t.domain_change.attention < -5) ||
                      (t.domain_change.speech    !== undefined && t.domain_change.speech    < -5)
                    )
                  );
                  if (atRisk.length === 0) return null;
                  return (
                    <div className="bg-amber-50 rounded-2xl p-5 shadow-sm border border-amber-300">
                      <div className="flex items-center gap-2 mb-1">
                        <Zap className="w-4 h-4 text-amber-600" />
                        <p className="text-sm font-bold text-amber-800">⚠️ Predictive Early Warning</p>
                        <span className="ml-auto bg-amber-500 text-white text-xs font-bold px-2 py-0.5 rounded-full">
                          {atRisk.length} children
                        </span>
                      </div>
                      <p className="text-xs text-amber-700 mb-4">
                        AI has identified children currently at Medium Risk with declining attention or speech scores —
                        predicted to deteriorate to High Risk without intervention.
                      </p>
                      <div className="space-y-2">
                        {atRisk.map((t, i) => {
                          const decliningDomains = Object.entries(t.domain_change)
                            .filter(([, v]) => (v as number) < -5)
                            .map(([k, v]) => `${k.slice(0,3)} ${v}%`);
                          return (
                            <div key={i} className="bg-white rounded-xl p-3 border border-amber-200 flex items-center justify-between">
                              <div>
                                <p className="text-xs font-semibold text-gray-800">
                                  Child {i + 1} · {t.session_count} screenings
                                </p>
                                <div className="flex gap-1 mt-1 flex-wrap">
                                  {decliningDomains.map(d => (
                                    <span key={d} className="text-xs bg-red-100 text-red-700 px-1.5 py-0.5 rounded-full">
                                      📉 {d}
                                    </span>
                                  ))}
                                </div>
                              </div>
                              <div className="text-right">
                                <span className="text-xs font-bold px-2 py-1 rounded-full bg-amber-400 text-white">
                                  Medium → High?
                                </span>
                                <p className="text-xs text-gray-400 mt-1">{t.latest_screened}</p>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                      <p className="text-xs text-amber-600 mt-3 italic">
                        🤖 AI Prediction based on domain score trajectory analysis across {liveImpact.summary.total_sessions} screenings
                      </p>
                    </div>
                  );
                })()}

                {liveImpact.trajectory_details.length > 0 && (
                  <div className="bg-white rounded-2xl p-5 shadow-sm border border-gray-100">
                    <p className="text-sm font-semibold text-gray-700 mb-4">Child Risk Trajectories</p>
                    <div className="space-y-3">
                      {liveImpact.trajectory_details.map((t, i) => {
                        const bgColor =
                          t.trajectory === "improved"     ? "bg-green-50 border-green-200" :
                          t.trajectory === "deteriorated" ? "bg-red-50 border-red-200" :
                          "bg-gray-50 border-gray-200";
                        const icon =
                          t.trajectory === "improved"     ? <TrendingUp  className="w-4 h-4 text-green-500" /> :
                          t.trajectory === "deteriorated" ? <TrendingDown className="w-4 h-4 text-red-500" /> :
                          <Activity className="w-4 h-4 text-gray-400" />;
                        const riskColor = (r: string) =>
                          r === "HIGH_RISK" ? "#EF4444" : r === "MEDIUM_RISK" ? "#F59E0B" : "#10B981";
                        const riskShort = (r: string) =>
                          r === "HIGH_RISK" ? "High" : r === "MEDIUM_RISK" ? "Medium" : "Low";
                        return (
                          <div key={i} className={`rounded-xl p-3 border ${bgColor}`}>
                            <div className="flex items-center justify-between mb-2">
                              <div className="flex items-center gap-2">
                                {icon}
                                <span className="text-xs font-semibold text-gray-700">
                                  Child {i + 1} · {t.session_count} screenings
                                </span>
                              </div>
                              <span className="text-xs text-gray-400">
                                {t.first_screened} → {t.latest_screened}
                              </span>
                            </div>
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="text-xs font-bold px-2 py-0.5 rounded-full text-white"
                                style={{ backgroundColor: riskColor(t.first_risk) }}>
                                {riskShort(t.first_risk)}
                              </span>
                              <span className="text-gray-400 text-xs">→</span>
                              <span className="text-xs font-bold px-2 py-0.5 rounded-full text-white"
                                style={{ backgroundColor: riskColor(t.latest_risk) }}>
                                {riskShort(t.latest_risk)}
                              </span>
                              {Object.entries(t.domain_change).map(([domain, change]) => (
                                (change as number) !== 0 && (
                                  <span key={domain} className={`text-xs px-1.5 py-0.5 rounded-full ${
                                    (change as number) > 0 ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"
                                  }`}>
                                    {domain.slice(0,3)} {(change as number) > 0 ? "+" : ""}{change}%
                                  </span>
                                )
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                {liveImpact.persistent_high_risk.length > 0 && (
                  <div className="bg-white rounded-2xl p-5 shadow-sm border border-red-200">
                    <div className="flex items-center gap-2 mb-3">
                      <AlertTriangle className="w-4 h-4 text-red-600" />
                      <p className="text-sm font-semibold text-red-700">Auto-Escalated: Persistent High Risk</p>
                    </div>
                    <p className="text-xs text-gray-500 mb-3">
                      Children screened 3+ times with consistently HIGH_RISK — automatically flagged for CDPO review
                    </p>
                    <div className="space-y-2">
                      {liveImpact.persistent_high_risk.map((c, i) => (
                        <div key={i} className="flex items-center justify-between bg-red-50 rounded-xl p-3">
                          <div>
                            <p className="text-xs font-semibold text-gray-800">AWC {c.awc_code} · {c.mandal}</p>
                            <p className="text-xs text-gray-500">{c.session_count} screenings over {c.days_monitored} days</p>
                          </div>
                          <span className="bg-red-500 text-white text-xs font-bold px-2 py-1 rounded-full">ESCALATE</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </>
            ) : (
              <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                <Activity className="w-12 h-12 text-gray-300 mx-auto mb-3" />
                <p className="text-gray-500">No live screening data available yet.</p>
                <p className="text-xs text-gray-400 mt-1">Complete some screenings to see impact data here.</p>
              </div>
            )}
          </>
        )}

        {/* ── ICDS SYNC TAB ── */}
        {activeTab === "icds" && (
          <>
            <SectionHeader
              title="ICDS Portal Sync"
              subtitle={`Govt data integration — ${scopeLabel}`}
            />

            {/* Status card */}
            <div className="bg-gradient-to-br from-blue-600 to-indigo-700 rounded-2xl p-5 text-white">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2">
                  <Wifi className="w-5 h-5" />
                  <span className="font-semibold">ICDS-WCD Portal</span>
                </div>
                <span className="text-xs bg-white/20 px-2 py-1 rounded-full">
                  {icdsStatus?.last_sync?.status === "never_synced" || !icdsStatus?.last_sync?.synced_at
                    ? "Not synced yet" : "Connected"}
                </span>
              </div>
              <div className="grid grid-cols-3 gap-4 mb-4">
                <div className="text-center">
                  <div className="text-2xl font-bold">{icdsStatus?.today_accepted ?? 0}</div>
                  <div className="text-blue-200 text-xs mt-1">Synced Today</div>
                </div>
                <div className="text-center border-x border-white/20">
                  <div className="text-2xl font-bold text-orange-300">
                    {icdsStatus?.pending_count ?? "—"}
                  </div>
                  <div className="text-blue-200 text-xs mt-1">Pending</div>
                </div>
                <div className="text-center">
                  <div className="text-2xl font-bold">
                    {icdsStatus?.last_sync?.records_rejected ?? 0}
                  </div>
                  <div className="text-blue-200 text-xs mt-1">Rejected</div>
                </div>
              </div>
              {icdsStatus?.last_sync?.synced_at && (
                <div className="text-xs text-blue-200 flex items-center gap-1 mb-1">
                  <Clock className="w-3 h-3" />
                  Last sync: {new Date(icdsStatus.last_sync.synced_at).toLocaleString()}
                </div>
              )}
              {icdsStatus?.last_sync?.icds_reference && (
                <div className="text-xs text-blue-200 font-mono">
                  Ref: {icdsStatus.last_sync.icds_reference}
                </div>
              )}
            </div>

            {/* DPDP compliance note */}
            <div className="bg-green-50 border border-green-200 rounded-2xl p-4 flex items-start gap-3">
              <ShieldCheck className="w-5 h-5 text-green-600 mt-0.5 flex-shrink-0" />
              <div>
                <p className="text-sm font-semibold text-green-800">DPDP 2023 Compliant</p>
                <p className="text-xs text-green-600 mt-0.5">
                  Names, photos, and biometric data are excluded from the ICDS payload.
                  Only anonymised child IDs, risk scores, and district codes are transmitted.
                  Full audit trail maintained per §4 of DPDP Act 2023.
                </p>
              </div>
            </div>

            {/* Sync Now button */}
            <button
              onClick={triggerSync}
              disabled={syncLoading}
              className={`w-full py-4 rounded-2xl font-semibold flex items-center justify-center gap-2 transition-all ${
                syncLoading
                  ? "bg-gray-200 text-gray-400 cursor-not-allowed"
                  : "bg-indigo-600 text-white hover:bg-indigo-700 active:scale-95"
              }`}
            >
              {syncLoading
                ? <><RefreshCw className="w-5 h-5 animate-spin" /> Syncing to ICDS Portal...</>
                : <><Upload className="w-5 h-5" /> Sync Now to ICDS Portal</>
              }
            </button>

            {/* Last sync result */}
            {lastSyncResult && (
              <div className={`rounded-2xl p-4 border ${
                lastSyncResult.status === "error"
                  ? "bg-red-50 border-red-200"
                  : lastSyncResult.status === "nothing_to_sync"
                  ? "bg-gray-50 border-gray-200"
                  : "bg-green-50 border-green-200"
              }`}>
                <div className="flex items-center gap-2 mb-2">
                  {lastSyncResult.status === "error"
                    ? <XCircle className="w-5 h-5 text-red-500" />
                    : <CheckCircle className="w-5 h-5 text-green-500" />
                  }
                  <span className="font-semibold text-sm">
                    {lastSyncResult.status === "nothing_to_sync"
                      ? "All records already synced"
                      : lastSyncResult.status === "error"
                      ? "Sync failed"
                      : `Sync complete — ${lastSyncResult.records_accepted} records accepted`
                    }
                  </span>
                </div>
                {lastSyncResult.icds_reference && (
                  <p className="text-xs font-mono text-gray-600">
                    ICDS Ref: {lastSyncResult.icds_reference}
                  </p>
                )}
                {lastSyncResult.records_rejected > 0 && (
                  <p className="text-xs text-orange-600 mt-1">
                    {lastSyncResult.records_rejected} rejected (missing consent or incomplete data)
                  </p>
                )}
                {lastSyncResult.dpdp_note && (
                  <p className="text-xs text-gray-400 mt-1">{lastSyncResult.dpdp_note}</p>
                )}
              </div>
            )}

            {/* Audit log */}
            {icdsLog.length > 0 ? (
              <>
                <SectionHeader title="Sync Audit Log" subtitle="All ICDS transmissions — compliance record" />
                <div className="space-y-3">
                  {icdsLog.map((log, i) => (
                    <div key={i} className="bg-white rounded-2xl p-4 shadow-sm border border-gray-100">
                      <div className="flex items-start justify-between mb-2">
                        <div>
                          <p className="text-sm font-semibold text-gray-900 font-mono">
                            {log.icds_reference}
                          </p>
                          <p className="text-xs text-gray-500 mt-0.5">
                            {new Date(log.synced_at).toLocaleString()} · {log.district}
                          </p>
                        </div>
                        <span className={`text-xs px-2 py-1 rounded-full font-semibold ${
                          log.icds_status === "success"
                            ? "bg-green-100 text-green-700"
                            : log.icds_status === "partial_success"
                            ? "bg-yellow-100 text-yellow-700"
                            : "bg-red-100 text-red-700"
                        }`}>
                          {log.icds_status}
                        </span>
                      </div>
                      <div className="flex gap-4 text-xs text-gray-500">
                        <span>Pushed: <strong>{log.records_pushed}</strong></span>
                        <span className="text-green-600">Accepted: <strong>{log.records_accepted}</strong></span>
                        {log.records_rejected > 0 && (
                          <span className="text-orange-500">Rejected: <strong>{log.records_rejected}</strong></span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              !lastSyncResult && (
                <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                  <Upload className="w-10 h-10 text-gray-300 mx-auto mb-3" />
                  <p className="text-gray-500 text-sm font-medium">No sync history yet</p>
                  <p className="text-gray-400 text-xs mt-1">
                    Press "Sync Now" to push screening records to the ICDS portal
                  </p>
                </div>
              )
            )}
          </>
        )}

        {/* ── ALERTS TAB ── */}
        {activeTab === "alerts" && (
          <>
            <SectionHeader
              title="Priority Alerts"
              subtitle={`High-risk children pending follow-up — ${scopeLabel}`}
            />
            {alerts.length === 0 ? (
              <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
                <CheckCircle className="w-12 h-12 text-green-400 mx-auto mb-3" />
                <p className="font-semibold text-gray-700">All follow-ups complete!</p>
              </div>
            ) : (
              <div className="space-y-3">
                {alerts.map((alert, i) => {
                  const isLive = alert.alert_source === "live_screening";
                  return (
                    <div key={i} className={`bg-white rounded-2xl p-4 shadow-sm border-l-4 ${
                      isLive ? "border-red-500" : "border-orange-400"
                    }`}>
                      <div className="flex items-start justify-between mb-2">
                        <div>
                          <p className="font-semibold text-gray-900">{alert.child_name || alert.child_id}</p>
                          <p className="text-xs text-gray-500">
                            {alert.gender === "M" ? "Boy" : "Girl"} · {alert.age_months}m · AWC {alert.awc_code}
                          </p>
                          {alert.screened_at && (
                            <p className="text-xs text-gray-400 mt-0.5">
                              Screened: {new Date(alert.screened_at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}
                            </p>
                          )}
                        </div>
                        <div className="flex flex-col items-end gap-1">
                          <span className="bg-red-100 text-red-600 text-xs font-semibold px-2 py-1 rounded-full">HIGH RISK</span>
                          <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                            isLive ? "bg-blue-100 text-blue-700" : "bg-orange-100 text-orange-700"
                          }`}>
                            {isLive ? "Live screening" : "ECD baseline"}
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-1 text-xs text-gray-500 mb-2">
                        <MapPin className="w-3 h-3" />
                        {alert.mandal}, {alert.district}
                      </div>
                      {alert.referral_reason && (
                        <div className="bg-red-50 rounded-lg px-3 py-2 text-xs text-red-700">
                          <span className="font-semibold">Referral:</span> {alert.referral_reason}
                          {alert.referral_type && ` → ${alert.referral_type}`}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </>
        )}

      </div>
    </div>
  );
}