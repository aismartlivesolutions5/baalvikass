import { useEffect, useMemo, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { RiskBadge } from "@/components/domain/RiskBadge";
import { ScoreCircle } from "@/components/domain/ScoreCircle";
import {
  Video, User, Calendar, MapPin, Phone, FileDown,
  TrendingUp, TrendingDown, Minus, ChevronDown, ChevronUp,
  AlertTriangle, CheckCircle, RefreshCw, Baby, Share2, Sparkles,
} from "lucide-react";
import { downloadFullReport } from "@/utils/reportGenerator";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import type { Child, ScreeningResult } from "@/types/frontend.types";
import { getAuthSession } from "@/lib/auth";

const BASE = "http://localhost:8000";

// ── Types ─────────────────────────────────────────────────────────────────────

interface DomainScore {
  domain: string;
  label_te: string;
  current_score: number;
  previous_score?: number;
  change?: number;
  status?: "improved" | "no_change" | "declined";
}

interface ActivityPlan {
  child_id: string;
  age_months: number;
  risk_level: string;
  comparison: {
    has_previous: boolean;
    current_date: string;
    previous_date?: string;
    current_risk: string;
    previous_risk?: string;
    risk_changed: boolean;
    risk_improved: boolean;
    domains: DomainScore[];
    overall_improved: boolean;
    stagnant_domains: string[];
  };
  activity_plan_te: string;
  plan_type: "first_time" | "continuation" | "escalated";
  weak_domains: string[];
  escalation_needed: boolean;
}

// ── Domain bar ────────────────────────────────────────────────────────────────

function DomainBar({
  domain, score, prevScore, status, labelTe,
}: {
  domain: string; score: number; prevScore?: number;
  status?: string; labelTe: string;
}) {
  const color =
    score >= 75 ? "#10B981" :
    score >= 50 ? "#F59E0B" : "#EF4444";

  const icon =
    status === "improved"  ? <TrendingUp  className="w-3 h-3 text-green-500" /> :
    status === "declined"  ? <TrendingDown className="w-3 h-3 text-red-500" />  :
    status === "no_change" ? <Minus       className="w-3 h-3 text-gray-400" />  :
    null;

  return (
    <div className="mb-3">
      <div className="flex justify-between items-center mb-1">
        <span className="text-sm text-gray-700">{labelTe}</span>
        <div className="flex items-center gap-1.5">
          {icon}
          <span className="text-sm font-bold" style={{ color }}>{score}%</span>
          {prevScore !== undefined && (
            <span className="text-xs text-gray-400">← {prevScore}%</span>
          )}
        </div>
      </div>
      <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-700"
          style={{ width: `${score}%`, backgroundColor: color }}
        />
      </div>
    </div>
  );
}

// ── Risk timeline ─────────────────────────────────────────────────────────────

function RiskTimeline({ history }: { history: ScreeningResult[] }) {
  const sorted = [...history].sort(
    (a, b) => new Date(a.date).getTime() - new Date(b.date).getTime()
  );

  const dotColor = (risk: string) =>
    risk === "high" ? "#EF4444" : risk === "medium" ? "#F59E0B" : "#10B981";

  const riskLabel = (r: string) =>
    r === "high" ? "అధిక ప్రమాదం" : r === "medium" ? "మధ్యస్థ" : "తక్కువ";

  return (
    <div className="relative">
      {/* Connecting line */}
      <div className="absolute left-3 top-4 bottom-4 w-0.5 bg-gray-200" />
      <div className="space-y-4">
        {sorted.map((s, i) => (
          <div key={s.id} className="flex items-start gap-4 relative">
            <div
              className="w-6 h-6 rounded-full flex-shrink-0 border-2 border-white shadow-sm z-10"
              style={{ backgroundColor: dotColor(s.riskLevel) }}
            />
            <div className="flex-1 bg-gray-50 rounded-xl p-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold" style={{ color: dotColor(s.riskLevel) }}>
                  {riskLabel(s.riskLevel)}
                </span>
                <span className="text-xs text-gray-400">{s.date}</span>
              </div>
              <div className="text-sm font-bold text-gray-800 mt-0.5">{s.score}/100</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Main ──────────────────────────────────────────────────────────────────────

export default function ChildDetail() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [child, setChild] = useState<Child | null>(null);
  const [screeningHistory, setScreeningHistory] = useState<ScreeningResult[]>([]);
  const [loading, setLoading] = useState(true);

  // Activity plan state
  const [activityPlan, setActivityPlan] = useState<ActivityPlan | null>(null);
  const [planLoading, setPlanLoading] = useState(false);
  const [aiExplanation, setAiExplanation] = useState<{ te: string; en: string } | null>(null);
  const [aiLoading, setAiLoading] = useState(false);

  // Comparison toggle
  const [showComparison, setShowComparison] = useState(false);

  useEffect(() => { loadChildDetails(); }, [id]);

  const loadChildDetails = async () => {
    if (!id) return;
    try {
      setLoading(true);
      const { child, history } = await ChildrenService.getChildWithHistory(id);
      setChild(child);
      setScreeningHistory(history);

      // Fetch activity plan if child has ANY screening (shows domains + comparison if 2+)
      const sorted = [...history].sort(
        (a, b) => new Date(b.date).getTime() - new Date(a.date).getTime()
      );
      if (sorted.length >= 1) {
        fetchActivityPlan(child.id);
        // Fetch AI explanation for latest session
        if (sorted[0].id) fetchAiExplanation(sorted[0].id);
      }
    } catch (e: any) {
      toast.error("Failed to load child details");
    } finally {
      setLoading(false);
    }
  };

  const fetchAiExplanation = async (sessionId: string) => {
    try {
      setAiLoading(true);
      const resp = await fetch(`${BASE}/api/screening/explain/${sessionId}`);
      if (resp.ok) {
        const data = await resp.json();
        setAiExplanation({ te: data.explanation_te, en: data.explanation_en });
      }
    } catch (e) {
      console.warn("AI explanation unavailable:", e);
    } finally {
      setAiLoading(false);
    }
  };

  const fetchActivityPlan = async (childId: string) => {
    setPlanLoading(true);
    try {
      const res = await fetch(`${BASE}/api/children/${childId}/activity-plan`, {
        method: "POST",
      });
      if (!res.ok) throw new Error(`${res.status}`);
      const data: ActivityPlan = await res.json();
      setActivityPlan(data);
    } catch (e) {
      console.error("Activity plan load failed:", e);
    } finally {
      setPlanLoading(false);
    }
  };

  const sortedHistory = useMemo(() =>
    [...screeningHistory].sort(
      (a, b) => new Date(b.date).getTime() - new Date(a.date).getTime()
    ), [screeningHistory]
  );

  const latestScreening = sortedHistory[0];

  // Infant routing: age ≤ 18 months goes to infant assessment
  const startScreening = () => {
    if (!child) return;
    sessionStorage.setItem("screeningChildId", child.id);
    sessionStorage.setItem("screeningChildName", child.name);
    sessionStorage.setItem("screeningChildAge", String(child.ageMonths));

    if (child.ageMonths <= 18) {
      navigate("/screening/infant", {
        state: {
          childId: child.id,
          ageMonths: child.ageMonths,
        },
      });
    } else {
      navigate("/screening/video-options");
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading child details...</p>
        </div>
      </div>
    );
  }

  if (!child) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center p-6">
        <div className="text-center">
          <h2 className="text-xl font-semibold mb-2">Child not found</h2>
          <Button onClick={() => navigate("/children")}>Back to Children</Button>
        </div>
      </div>
    );
  }

  const planType = activityPlan?.plan_type;

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Child Details" showBack />

      <div className="px-4 mt-4 space-y-4">

        {/* ── Child Info ─────────────────────────────────────────────── */}
        <Card>
          <CardContent className="p-6">
            <div className="flex items-start gap-4 mb-4">
              <div className="w-16 h-16 bg-primary/10 rounded-full flex items-center justify-center">
                {child.ageMonths <= 18
                  ? <Baby className="w-8 h-8 text-primary" />
                  : <User className="w-8 h-8 text-primary" />
                }
              </div>
              <div className="flex-1">
                <h2 className="text-xl font-bold">{child.name}</h2>
                <p className="text-muted-foreground">
                  {child.age} · {child.gender === "M" ? "అబ్బాయి" : "అమ్మాయి"}
                </p>
                {child.ageMonths <= 18 && (
                  <span className="inline-block mt-1 text-xs bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full">
                    శిశు మూల్యాంకనం (Infant)
                  </span>
                )}
                {child.ageMonths > 18 && child.ageMonths <= 36 && (
                  <span className="inline-block mt-1 text-xs bg-purple-100 text-purple-700 px-2 py-0.5 rounded-full">
                    టాడ్లర్ స్క్రీనింగ్ (Toddler)
                  </span>
                )}
              </div>
            </div>
            <div className="space-y-2">
              <div className="flex items-center gap-3 text-sm">
                <User className="w-4 h-4 text-muted-foreground" />
                <span>తల్లి/తండ్రి: {child.parentName}</span>
              </div>
              <div className="flex items-center gap-3 text-sm">
                <Phone className="w-4 h-4 text-muted-foreground" />
                <span>{child.parentPhone}</span>
              </div>
              {child.address && (
                <div className="flex items-center gap-3 text-sm">
                  <MapPin className="w-4 h-4 text-muted-foreground" />
                  <span>{child.address}</span>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* ── Start Screening ────────────────────────────────────────── */}
        <Button onClick={startScreening} fullWidth size="lg" variant="action">
          <Video className="w-5 h-5 mr-2" />
          {child.ageMonths <= 18 ? "శిశు మూల్యాంకనం ప్రారంభించు" : child.ageMonths <= 36 ? "టాడ్లర్ స్క్రీనింగ్ ప్రారంభించు" : "కొత్త స్క్రీనింగ్ ప్రారంభించు"}
        </Button>

        {/* ── Latest Screening ───────────────────────────────────────── */}
        {latestScreening && (
          <Card>
            <CardContent className="p-6">
              <h3 className="font-semibold mb-4">చివరి స్క్రీనింగ్</h3>
              <div className="flex items-center gap-3 mb-4">
                <ScoreCircle
                  score={latestScreening.score}
                  size="sm"
                  riskLevel={latestScreening.riskLevel}
                />
                <div>
                  <RiskBadge level={latestScreening.riskLevel} />
                  <p className="text-xs text-muted-foreground mt-1">{latestScreening.date}</p>
                </div>
              </div>

              {/* Domain scores - always show when activity plan loaded */}
              {activityPlan && activityPlan.comparison.domains.length > 0 && (
                <div className="mt-3 pt-3 border-t">
                  <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">
                    వివరణాత్మక స్కోర్లు
                  </p>
                  {activityPlan.comparison.domains.map((d) => (
                    <DomainBar
                      key={d.domain}
                      domain={d.domain}
                      labelTe={d.label_te}
                      score={d.current_score}
                      prevScore={showComparison ? d.previous_score : undefined}
                      status={showComparison ? d.status : undefined}
                    />
                  ))}
                </div>
              )}

              {/* Compare with previous button */}
              {activityPlan?.comparison.has_previous && (
                <button
                  onClick={() => setShowComparison(!showComparison)}
                  className="flex items-center gap-2 text-sm font-medium text-indigo-600 mt-3 hover:text-indigo-700"
                >
                  {showComparison ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                  {showComparison ? "పోలిక దాచు" : "గత స్క్రీనింగ్‌తో పోల్చు"}
                </button>
              )}

              {/* Comparison detail */}
              {showComparison && activityPlan?.comparison.has_previous && (
                <div className="mt-3 p-3 bg-gray-50 rounded-xl border border-gray-200">
                  <div className="flex items-center justify-between mb-3">
                    <div className="text-center">
                      <p className="text-xs text-gray-500">గత స్క్రీనింగ్</p>
                      <p className="text-sm font-semibold">{activityPlan.comparison.previous_date}</p>
                      <RiskBadge level={activityPlan.comparison.previous_risk as any} size="sm" />
                    </div>
                    <div className="flex-1 flex justify-center">
                      {activityPlan.comparison.risk_improved
                        ? <TrendingUp className="w-6 h-6 text-green-500" />
                        : activityPlan.comparison.risk_changed
                          ? <TrendingDown className="w-6 h-6 text-red-500" />
                          : <Minus className="w-6 h-6 text-gray-400" />
                      }
                    </div>
                    <div className="text-center">
                      <p className="text-xs text-gray-500">ఇప్పటి స్క్రీనింగ్</p>
                      <p className="text-sm font-semibold">{activityPlan.comparison.current_date}</p>
                      <RiskBadge level={activityPlan.comparison.current_risk as any} size="sm" />
                    </div>
                  </div>

                  {/* Overall improvement message */}
                  {activityPlan.comparison.risk_improved ? (
                    <div className="flex items-center gap-2 bg-green-50 text-green-700 rounded-lg p-2 text-sm">
                      <CheckCircle className="w-4 h-4 flex-shrink-0" />
                      <span>మెరుగుదల కనిపిస్తోంది! కార్యకలాపాలు కొనసాగించండి.</span>
                    </div>
                  ) : activityPlan.comparison.risk_changed && !activityPlan.comparison.risk_improved ? (
                    <div className="flex items-center gap-2 bg-red-50 text-red-700 rounded-lg p-2 text-sm">
                      <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                      <span>ప్రమాద స్థాయి పెరిగింది. కొత్త కార్యకలాపాలు అవసరం.</span>
                    </div>
                  ) : activityPlan.comparison.stagnant_domains.length > 0 ? (
                    <div className="flex items-center gap-2 bg-orange-50 text-orange-700 rounded-lg p-2 text-sm">
                      <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                      <span>మునుపటి కార్యకలాపాలు పని చేయలేదు. కొత్త కార్యకలాపాలు క్రింద చూడండి.</span>
                    </div>
                  ) : null}
                </div>
              )}

              <div className="mt-4 pt-4 border-t flex justify-center">
                <button
                  onClick={() => downloadFullReport(
                    { name: child.name, age: child.age, gender: child.gender,
                      parentName: child.parentName, parentPhone: child.parentPhone,
                      address: child.address },
                    latestScreening
                  )}
                  className="flex items-center gap-2 text-sm font-semibold text-primary hover:text-primary/80"
                >
                  <FileDown className="w-4 h-4" />
                  పూర్తి నివేదిక చూడు
                </button>
              </div>
            </CardContent>
          </Card>
        )}

        {/* ── AI Explanation Card ───────────────────────────────────── */}
        {(aiLoading || aiExplanation) && latestScreening && (
          <Card style={{ background: "linear-gradient(135deg, #1e1b4b 0%, #312e81 100%)", border: "1px solid #4f46e5" }}>
            <CardContent className="p-5">
              <div className="flex items-center gap-2 mb-3">
                <div className="w-7 h-7 rounded-full bg-indigo-400/20 flex items-center justify-center">
                  <Sparkles className="w-4 h-4 text-indigo-300" />
                </div>
                <span className="text-sm font-bold text-indigo-100">AI విశ్లేషణ</span>
                <span className="text-xs text-indigo-300 ml-1">· AI Analysis</span>
                {aiLoading && (
                  <div className="ml-auto flex gap-1">
                    {[0,1,2].map(i => (
                      <div key={i} className="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-bounce"
                        style={{ animationDelay: `${i * 0.15}s` }} />
                    ))}
                  </div>
                )}
              </div>

              {aiLoading && !aiExplanation && (
                <div className="space-y-2">
                  <div className="h-3 bg-indigo-800/50 rounded animate-pulse w-full" />
                  <div className="h-3 bg-indigo-800/50 rounded animate-pulse w-4/5" />
                  <div className="h-3 bg-indigo-800/50 rounded animate-pulse w-3/5" />
                  <p className="text-xs text-indigo-400 mt-2">AI అర్థం చేసుకుంటోంది...</p>
                </div>
              )}

              {aiExplanation && (
                <div className="space-y-3">
                  <div className="bg-indigo-900/50 rounded-xl p-4 border border-indigo-700/50">
                    <p className="text-sm text-indigo-100 leading-relaxed" style={{ direction: "auto" }}>
                      {aiExplanation.te}
                    </p>
                  </div>
                  <div className="bg-indigo-900/30 rounded-xl p-3 border border-indigo-800/50">
                    <p className="text-xs text-indigo-300 leading-relaxed italic">
                      {aiExplanation.en}
                    </p>
                  </div>
                  <p className="text-xs text-indigo-500 flex items-center gap-1">
                    <Sparkles className="w-3 h-3" />
                    Groq AI ద్వారా రూపొందించబడింది · Generated by Groq AI
                  </p>
                </div>
              )}
            </CardContent>
          </Card>
        )}

        {/* ── Activity Plan (all risk levels) ───────────────────────── */}
        {activityPlan && (
          <Card className={`border-l-4 ${
            planType === "escalated"    ? "border-red-500" :
            planType === "continuation" ? "border-green-500" :
            activityPlan.risk_level === "low" ? "border-green-400" :
                                          "border-amber-500"
          }`}>
            <CardContent className="p-5">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <h3 className="font-semibold text-gray-900">కార్యకలాప ప్రణాళిక</h3>
                  <p className="text-xs text-gray-500 mt-0.5">
                    {planType === "escalated"
                      ? "⚠️ గత కార్యకలాపాలు పని చేయలేదు — కొత్త విధానం"
                      : planType === "continuation"
                        ? "✅ మెరుగుదల ఉంది — కొనసాగించండి"
                        : activityPlan.risk_level === "low"
                          ? "✅ అభివృద్ధి సాధారణంగా ఉంది"
                          : "🆕 మొదటి స్క్రీనింగ్ — ప్రారంభ ప్రణాళిక"
                    }
                  </p>
                </div>
                <button
                  onClick={() => child && fetchActivityPlan(child.id)}
                  disabled={planLoading}
                  className="p-1.5 text-gray-400 hover:text-gray-600"
                >
                  <RefreshCw className={`w-4 h-4 ${planLoading ? "animate-spin" : ""}`} />
                </button>
              </div>

              {planLoading ? (
                <div className="flex items-center gap-2 text-sm text-gray-500 py-4">
                  <div className="w-4 h-4 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
                  కార్యకలాపాలు రూపొందిస్తోంది...
                </div>
              ) : activityPlan ? (
                <>
                  {/* Escalation warning */}
                  {activityPlan.escalation_needed && (
                    <div className="bg-red-50 border border-red-200 rounded-lg p-3 mb-3 flex items-start gap-2">
                      <AlertTriangle className="w-4 h-4 text-red-600 mt-0.5 flex-shrink-0" />
                      <p className="text-sm text-red-700">
                        అధిక ప్రమాదం + మెరుగుదల లేదు. CDPOకి నివేదించండి మరియు PHCకి రిఫర్ చేయండి.
                      </p>
                    </div>
                  )}

                  {/* Activity plan in Telugu */}
                  <div className="bg-amber-50 rounded-xl p-4 border border-amber-100">
                    <p className="text-sm leading-relaxed text-gray-800 whitespace-pre-line">
                      {activityPlan.activity_plan_te}
                    </p>
                  </div>

                  {/* Weak domains pills */}
                  {activityPlan.weak_domains.length > 0 && (
                    <div className="flex flex-wrap gap-2 mt-3">
                      <span className="text-xs text-gray-500">దృష్టి అవసరం:</span>
                      {activityPlan.weak_domains.map((d) => (
                        <span
                          key={d}
                          className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded-full"
                        >
                          {activityPlan.comparison.domains.find(x => x.domain === d)?.label_te || d}
                        </span>
                      ))}
                    </div>
                  )}
                </>
              ) : (
                <p className="text-sm text-gray-500 py-2">
                  కార్యకలాప ప్రణాళిక లోడ్ కాలేదు.
                </p>
              )}
            </CardContent>
          </Card>
        )}

        {/* ── Parent Report Card ─────────────────────────────────────── */}
        {latestScreening && (
          <button
            onClick={() => {
              const session = getAuthSession();
              navigate(`/children/${child.id}/parent-report`, {
                state: {
                  child,
                  latestScreening,
                  activityPlan,
                  workerName: session?.full_name ?? "",
                  centerName: session?.center_name ?? "",
                },
              });
            }}
            className="w-full flex items-center justify-center gap-3 bg-green-500 hover:bg-green-600 active:bg-green-700 text-white font-bold py-4 rounded-2xl shadow-md transition-colors"
          >
            <Share2 className="w-5 h-5" />
            తల్లిదండ్రుల కార్డ్ — WhatsApp పంపు
          </button>
        )}

        {/* ── Risk Timeline ──────────────────────────────────────────── */}
        {sortedHistory.length >= 2 && (
          <Card>
            <CardContent className="p-6">
              <h3 className="font-semibold mb-4">అభివృద్ధి చరిత్ర</h3>
              <RiskTimeline history={sortedHistory} />
            </CardContent>
          </Card>
        )}

        {/* ── Screening History List ─────────────────────────────────── */}
        {sortedHistory.length > 0 && (
          <Card>
            <CardContent className="p-6">
              <h3 className="font-semibold mb-4">స్క్రీనింగ్ చరిత్ర</h3>
              <div className="space-y-3">
                {sortedHistory.map((screening) => (
                  <div
                    key={screening.id}
                    className="flex items-center justify-between p-3 bg-muted rounded-lg cursor-pointer hover:bg-muted/80"
                    onClick={() =>
                      navigate(`/results/${screening.id}`, {
                        state: {
                          child: {
                            name: child.name, age: child.age, gender: child.gender,
                            parentName: child.parentName, parentPhone: child.parentPhone,
                            address: child.address,
                          },
                        },
                      })
                    }
                  >
                    <div className="flex items-center gap-3">
                      <ScoreCircle score={screening.score} size="sm" riskLevel={screening.riskLevel} />
                      <div>
                        <RiskBadge level={screening.riskLevel} size="sm" />
                        <p className="text-xs text-muted-foreground mt-1">{screening.date}</p>
                      </div>
                    </div>
                    <Calendar className="w-4 h-4 text-muted-foreground" />
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}

      </div>
      <BottomNav />
    </div>
  );
}