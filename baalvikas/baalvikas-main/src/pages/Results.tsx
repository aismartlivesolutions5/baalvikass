import { useEffect, useState } from "react";
import { useParams, useNavigate, useSearchParams, useLocation } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent } from "@/components/ui/card";
import { RiskBadge } from "@/components/domain/RiskBadge";
import { ScoreCircle } from "@/components/domain/ScoreCircle";
import {
  Activity,
  Ear,
  Smile,
  MessageSquare,
  MapPin,
  Calendar,
  User,
  CheckCircle,
  FileDown,
  Sparkles,
} from "lucide-react";
import { ScreeningService } from "@/services";
import { toast } from "sonner";
import type { ScreeningResult } from "@/types/frontend.types";
import { downloadFullReport, type ReportChild } from "@/utils/reportGenerator";

// ─── Risk-based recommendation examples (English) ──────────────────────────
const EXAMPLES: Record<string, { worker?: string; parent: string; doctor?: string }> = {
  low: {
    parent:
      "Talk to your child every day — read stories together, sing songs, and play simple games. Encourage them to share their thoughts and keep spending quality time together.",
  },
  medium: {
    worker:
      "Do interactive activities with the child: play matching & puzzle games, show short educational videos, and ask simple questions to keep them engaged. Encourage participation and observe responses.",
    parent:
      "Talk to your child often throughout the day. Read books, tell stories, and sing songs. Ask questions and wait for their answers — play together daily.",
  },
  high: {
    worker:
      "Refer the child to a doctor at the nearest PHC immediately. Contact the CDPO and arrange a home visit within one week. Schedule screenings every two weeks until improvement is seen.",
    parent:
      "Please consult a doctor regarding your child's development as soon as possible. Early support helps — follow every doctor recommendation and attend all check-ups.",
    doctor:
      "Based on screening results, the child may be showing concerns in speech/attention/hearing and needs formal clinical evaluation. This is a screening-level concern, not a confirmed diagnosis.",
  },
};

// ─── Helper: example card ────────────────────────────────────────────────────
function ExampleBox({ text }: { text: string }) {
  return (
    <div className="mt-2 p-3 bg-gray-50 border border-gray-200 rounded-lg">
      <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-1">
        Example guidance
      </p>
      <p className="text-xs text-gray-600 leading-relaxed">{text}</p>
    </div>
  );
}

// ─── Recommendation section (Telugu from API + English example) ──────────────
function RecommendationSection({
  title,
  teluguText,
  exampleText,
  colorBorder,
  colorIconBg,
  colorIconText,
  colorBoxBg,
}: {
  title: string;
  teluguText?: string;
  exampleText: string;
  colorBorder: string;
  colorIconBg: string;
  colorIconText: string;
  colorBoxBg: string;
}) {
  return (
    <Card style={{ borderColor: colorBorder }}>
      <CardContent className="p-6">
        <div className="flex items-center gap-2 mb-3">
          <div style={{ backgroundColor: colorIconBg }} className="p-1.5 rounded-full">
            <User className="w-4 h-4" style={{ color: colorIconText }} />
          </div>
          <h3 className="font-semibold">{title}</h3>
        </div>

        {/* Telugu recommendation from API */}
        {teluguText && (
          <div
            className="p-4 rounded-lg border-l-4 border-blue-400"
            style={{ backgroundColor: colorBoxBg }}
          >
            <p className="text-sm leading-relaxed" style={{ direction: "auto" }}>
              {teluguText}
            </p>
            <p className="text-xs text-gray-400 italic mt-1">
              Telugu recommendation (auto-generated)
            </p>
          </div>
        )}

        <ExampleBox text={exampleText} />
      </CardContent>
    </Card>
  );
}

// ─── Main Component ─────────────────────────────────────────────────────────
export default function Results() {
  const { sessionId } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const [result, setResult] = useState<ScreeningResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [aiExplanation, setAiExplanation] = useState<{ te: string; en: string } | null>(null);
  const [aiLoading, setAiLoading] = useState(false);

  // Child passed via navigate state from ChildDetail
  const childFromState: ReportChild | undefined = location.state?.child;

  const resultId = sessionId || searchParams.get("session_id");

  useEffect(() => {
    if (resultId) loadResults();
  }, [resultId]);

  const loadResults = async () => {
    if (!resultId) return;
    try {
      setLoading(true);
      const data = await ScreeningService.getScreeningResult(resultId);
      setResult(data);
      // Fire AI explanation in background
      fetchAiExplanation(resultId);
    } catch (error: any) {
      console.error("Failed to load screening results:", error);
      toast.error("Failed to load screening results");
    } finally {
      setLoading(false);
    }
  };

  const fetchAiExplanation = async (sessionId: string) => {
    try {
      setAiLoading(true);
      const baseUrl = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
      const resp = await fetch(`${baseUrl}/api/screening/explain/${sessionId}`);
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

  const handleDownloadReport = () => {
    if (!result) return;
    downloadFullReport(childFromState || {}, result);
  };

  // ── Loading ───────────────────────────────────────────────────────────────
  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading results...</p>
        </div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center p-6">
        <div className="text-center">
          <h2 className="text-xl font-semibold mb-2">Results not found</h2>
          <button onClick={() => navigate(-1)} className="text-primary hover:underline">
            Go back
          </button>
        </div>
      </div>
    );
  }

  // ── Risk-aware config ─────────────────────────────────────────────────────
  const risk = result.riskLevel;
  const examples = EXAMPLES[risk] || EXAMPLES.low;
  const showWorkerRec = risk === "medium" || risk === "high";
  const showDoctorRec = risk === "high" && Boolean(result.recommendationsDoctor);

  // Inline colour tokens per risk level
  const workerStyle =
    risk === "high"
      ? { border: "#fca5a5", iconBg: "#fee2e2", iconText: "#dc2626", boxBg: "#fee2e2" }
      : { border: "#fcd34d", iconBg: "#fef3c7", iconText: "#d97706", boxBg: "#fef3c7" };

  const parentStyle =
    risk === "high"
      ? { border: "#fca5a5", iconBg: "#fee2e2", iconText: "#dc2626", boxBg: "#fee2e2" }
      : risk === "medium"
      ? { border: "#fcd34d", iconBg: "#fef3c7", iconText: "#d97706", boxBg: "#fef3c7" }
      : { border: "#86efac", iconBg: "#dcfce7", iconText: "#16a34a", boxBg: "#dcfce7" };
  const doctorStyle = { border: "#fca5a5", iconBg: "#fee2e2", iconText: "#dc2626", boxBg: "#fee2e2" };

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="min-h-screen bg-background pb-8">
      <PageHeader title="Screening Results" showBack />

      <div className="px-4 mt-4 space-y-4">
        {/* ── Overall Assessment ────────────────────────────────────────── */}
        <Card className="bg-gradient-to-br from-primary/5 to-primary/10 border-primary/20">
          <CardContent className="p-6">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-2xl font-bold mb-1">Assessment Complete</h2>
                <p className="text-sm text-muted-foreground flex items-center gap-2">
                  <Calendar className="w-4 h-4" />
                  {result.date}
                </p>
              </div>
              <CheckCircle className="w-12 h-12 text-success" />
            </div>

            <div className="flex items-center gap-4 mb-4">
              <ScoreCircle score={result.score} size="lg" riskLevel={result.riskLevel} />
              <div className="flex-1">
                <RiskBadge level={result.riskLevel} size="lg" />
                <p className="text-sm text-muted-foreground mt-2">Overall Development Score</p>
                {result.predictionMethod && (
                  <p className="text-xs text-muted-foreground mt-1">
                    Prediction method: {result.predictionMethod === "ML_MODEL" ? "ML Model" : "Rule Based"}
                  </p>
                )}
              </div>
            </div>

            {result.summary && (
              <div className="mt-4 p-4 bg-background/50 rounded-lg">
                <p className="text-sm" style={{ direction: "auto" }}>{result.summary}</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* ── AI Explanation Card ───────────────────────────────────────── */}
        {(aiLoading || aiExplanation) && (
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
                  {/* Telugu explanation — primary */}
                  <div className="bg-indigo-900/50 rounded-xl p-4 border border-indigo-700/50">
                    <p className="text-sm text-indigo-100 leading-relaxed" style={{ direction: "auto" }}>
                      {aiExplanation.te}
                    </p>
                  </div>
                  {/* English summary — secondary */}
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

        {/* ── Child Info (from navigate state) ────────────────────────── */}
        {childFromState && (childFromState.name || childFromState.parentName) && (
          <Card>
            <CardContent className="p-6">
              <h3 className="font-semibold mb-3 flex items-center gap-2">
                <User className="w-5 h-5 text-primary" />
                Child Information
              </h3>
              <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                {childFromState.name && (
                  <>
                    <span className="text-muted-foreground">Name</span>
                    <span className="font-medium">{childFromState.name}</span>
                  </>
                )}
                {childFromState.age && (
                  <>
                    <span className="text-muted-foreground">Age</span>
                    <span className="font-medium">{childFromState.age}</span>
                  </>
                )}
                {childFromState.gender && (
                  <>
                    <span className="text-muted-foreground">Gender</span>
                    <span className="font-medium">{childFromState.gender === "M" ? "Male" : "Female"}</span>
                  </>
                )}
                {childFromState.parentName && (
                  <>
                    <span className="text-muted-foreground">Parent</span>
                    <span className="font-medium">{childFromState.parentName}</span>
                  </>
                )}
                {childFromState.parentPhone && (
                  <>
                    <span className="text-muted-foreground">Phone</span>
                    <span className="font-medium">{childFromState.parentPhone}</span>
                  </>
                )}
                {childFromState.address && (
                  <>
                    <span className="text-muted-foreground">Address</span>
                    <span className="font-medium">{childFromState.address}</span>
                  </>
                )}
              </div>
            </CardContent>
          </Card>
        )}

        {/* ── Detailed Scores ─────────────────────────────────────────── */}
        <Card>
          <CardContent className="p-6">
            <h3 className="font-semibold mb-4 flex items-center gap-2">
              <Activity className="w-5 h-5 text-primary" />
              Detailed Assessment
            </h3>
            <div className="space-y-4">
              <div className="flex items-center justify-between p-4 bg-muted rounded-lg">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center">
                    <MessageSquare className="w-5 h-5 text-primary" />
                  </div>
                  <div>
                    <p className="font-medium">Speech & Language</p>
                    <p className="text-xs text-muted-foreground">Verbal communication and expression</p>
                  </div>
                </div>
                <ScoreCircle score={result.speechScore ?? result.score} size="sm" />
              </div>

              <div className="flex items-center justify-between p-4 bg-muted rounded-lg">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center">
                    <Activity className="w-5 h-5 text-primary" />
                  </div>
                  <div>
                    <p className="font-medium">Attention & Engagement</p>
                    <p className="text-xs text-muted-foreground">Focus and visual tracking</p>
                  </div>
                </div>
                <ScoreCircle score={result.attentionScore ?? result.score} size="sm" />
              </div>

              <div className="flex items-center justify-between p-4 bg-muted rounded-lg">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center">
                    <Ear className="w-5 h-5 text-primary" />
                  </div>
                  <div>
                    <p className="font-medium">Hearing Response</p>
                    <p className="text-xs text-muted-foreground">Reaction to audio cues</p>
                  </div>
                </div>
                <ScoreCircle score={result.hearingScore ?? result.score} size="sm" />
              </div>

              {result.expressionScore !== undefined && (
                <div className="flex items-center justify-between p-4 bg-muted rounded-lg">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center">
                      <Smile className="w-5 h-5 text-primary" />
                    </div>
                    <div>
                      <p className="font-medium">Expression Engagement</p>
                      <p className="text-xs text-muted-foreground">Facial expression and emotional engagement</p>
                    </div>
                  </div>
                  <ScoreCircle score={result.expressionScore} size="sm" />
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        {/* ── Key Observations ──────────────────────────────────────────── */}
        {result.reasons && result.reasons.length > 0 && (
          <Card>
            <CardContent className="p-6">
              <h3 className="font-semibold mb-3">Key Observations</h3>
              <ul className="space-y-2">
                {result.reasons.map((reason, index) => (
                  <li key={index} className="flex items-start gap-2 text-sm">
                    <span className="w-1.5 h-1.5 rounded-full bg-primary mt-1.5 shrink-0" />
                    <span>{reason}</span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        )}

        {/* ── RECOMMENDATIONS (risk-aware) ────────────────────────────── */}

        {/* Worker rec — only for medium (activities) & high (urgent referral) */}
        {showWorkerRec && (
          <RecommendationSection
            title={risk === "high" ? "Recommendations for Worker (Urgent)" : "Recommendations for Worker"}
            teluguText={result.recommendationsWorker}
            exampleText={examples.worker!}
            colorBorder={workerStyle.border}
            colorIconBg={workerStyle.iconBg}
            colorIconText={workerStyle.iconText}
            colorBoxBg={workerStyle.boxBg}
          />
        )}

        {/* Parent rec — always shown */}
        <RecommendationSection
          title="Recommendations for Parents"
          teluguText={result.recommendationsParent}
          exampleText={examples.parent}
          colorBorder={parentStyle.border}
          colorIconBg={parentStyle.iconBg}
          colorIconText={parentStyle.iconText}
          colorBoxBg={parentStyle.boxBg}
        />

        {showDoctorRec && (
          <RecommendationSection
            title="Recommendation for Doctor"
            teluguText={result.recommendationsDoctor}
            exampleText={examples.doctor || "Based on screening results, child needs clinical evaluation by a pediatric specialist."}
            colorBorder={doctorStyle.border}
            colorIconBg={doctorStyle.iconBg}
            colorIconText={doctorStyle.iconText}
            colorBoxBg={doctorStyle.boxBg}
          />
        )}

        {/* ── Download Full Report ──────────────────────────────────────── */}
        <Card style={{ backgroundColor: "#eff6ff", borderColor: "#bfdbfe" }}>
          <CardContent className="p-5">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="font-semibold" style={{ color: "#1e3a8a" }}>Full Screening Report</h3>
                <p className="text-xs mt-0.5" style={{ color: "#3b82f6" }}>
                  Includes child details, all scores & recommendations
                </p>
              </div>
              <button
                onClick={handleDownloadReport}
                className="flex items-center gap-2 text-white text-sm font-semibold px-4 py-2.5 rounded-lg transition-colors active:scale-95"
                style={{ backgroundColor: "#2563eb" }}
                onMouseEnter={(e) => ((e.target as HTMLElement).style.backgroundColor = "#1d4ed8")}
                onMouseLeave={(e) => ((e.target as HTMLElement).style.backgroundColor = "#2563eb")}
              >
                <FileDown className="w-4 h-4" />
                Download PDF
              </button>
            </div>
          </CardContent>
        </Card>

        {/* ── Location ──────────────────────────────────────────────────── */}
        {result.location && (
          <Card>
            <CardContent className="p-6">
              <div className="flex items-center gap-2 mb-2">
                <MapPin className="w-4 h-4 text-muted-foreground" />
                <h3 className="font-semibold text-sm">Screening Location</h3>
              </div>
              <p className="text-sm text-muted-foreground">{result.location}</p>
            </CardContent>
          </Card>
        )}

        {/* ── Session ID ────────────────────────────────────────────────── */}
        <Card className="bg-muted/50">
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Session ID: {result.id}</p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
} 