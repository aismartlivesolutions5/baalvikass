/**
 * Infant Assessment Page
 * =======================
 * Structured behavioral observation form for children 0–18 months.
 * Worker fills this in real-time while observing the child.
 *
 * Place at: src/pages/InfantAssessment.tsx
 */

import { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Eye, Ear, Smile, Activity, MessageSquare,
  CheckCircle, AlertTriangle, Baby, ChevronRight,
  Info,
} from "lucide-react";
import { toast } from "sonner";
import { API_BASE_URL } from "@/services/api";
import { getAuthSession } from "@/lib/auth";

const BASE = API_BASE_URL || "http://localhost:8000";

interface InfantScreeningLocationState {
  childId?: string;
  workerId?: string;
  ageMonths?: number;
  lat?: number;
  lng?: number;
  ecdChildId?: string;
}

const normalizeStoredValue = (raw: string | null): string => {
  const value = (raw || "").trim();
  const lowered = value.toLowerCase();
  if (!value || lowered === "null" || lowered === "undefined" || lowered === "none") {
    return "";
  }
  return value;
};

const parseOptionalNumber = (value: unknown): number | null => {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const num = Number(value);
  return Number.isFinite(num) ? num : null;
};

// ── Types ──────────────────────────────────────────────────────────────────
type ScoreLevel = "yes" | "partial" | "no" | null;

interface ObservationState {
  social_smile:     ScoreLevel;
  eye_contact:      ScoreLevel;
  visual_tracking:  ScoreLevel;
  sound_response:   ScoreLevel;
  startles:         boolean | null;
  motor_milestone:  ScoreLevel;
  vocalization:     ScoreLevel;
  feeding_concerns: boolean;
  feeding_notes:    string;
}

const SCORE_MAP: Record<Exclude<ScoreLevel, null>, number> = {
  yes: 1.0, partial: 0.5, no: 0.0,
};

// ── Age milestones helper text ──────────────────────────────────────────────
const AGE_PROMPTS: Record<string, {
  social_smile: string; eye_contact: string; visual_tracking: string;
  sound_response: string; motor_milestone: string; vocalization: string;
}> = {
  "0-3": {
    social_smile:    "Does the baby smile when you smile at them?",
    eye_contact:     "Does the baby look at your face and make eye contact?",
    visual_tracking: "Does the baby follow a moving toy/finger with their eyes?",
    sound_response:  "Does the baby respond to your voice or sounds?",
    motor_milestone: "Can the baby briefly lift their head when on tummy?",
    vocalization:    "Does the baby make cooing or soft sounds?",
  },
  "4-6": {
    social_smile:    "Does the baby laugh or squeal with delight?",
    eye_contact:     "Does the baby recognize and respond to familiar faces?",
    visual_tracking: "Does the baby reach for objects held in front of them?",
    sound_response:  "Does the baby turn toward sounds or familiar voices?",
    motor_milestone: "Can the baby roll from tummy to back?",
    vocalization:    "Does the baby babble (ba-ba, da-da) or make varied sounds?",
  },
  "7-9": {
    social_smile:    "Does the baby show stranger anxiety (hesitation with unfamiliar people)?",
    eye_contact:     "Does the baby look where you point?",
    visual_tracking: "Does the baby pass objects from one hand to the other?",
    sound_response:  "Does the baby respond to their own name?",
    motor_milestone: "Can the baby sit without support for a few seconds?",
    vocalization:    "Does the baby use consonant sounds like 'ba', 'ma', 'da'?",
  },
  "10-12": {
    social_smile:    "Does the baby wave bye-bye or clap hands?",
    eye_contact:     "Does the baby follow simple gestures like pointing?",
    visual_tracking: "Does the baby use a pincer grip (thumb + finger) to pick things?",
    sound_response:  "Does the baby understand 'no' or their name clearly?",
    motor_milestone: "Can the baby pull themselves up to stand?",
    vocalization:    "Does the baby say 'mama' or 'dada' with meaning?",
  },
  "13-18": {
    social_smile:    "Does the baby show emotions clearly (happy, upset, affectionate)?",
    eye_contact:     "Does the baby point to show you things they want?",
    visual_tracking: "Can the baby stack 2 blocks or put objects in a container?",
    sound_response:  "Does the baby follow 2-step instructions?",
    motor_milestone: "Can the baby walk independently (a few steps)?",
    vocalization:    "Does the baby use 5–10 words consistently?",
  },
};

function getAgeGroup(age: number): string {
  if (age <= 3) return "0-3";
  if (age <= 6) return "4-6";
  if (age <= 9) return "7-9";
  if (age <= 12) return "10-12";
  return "13-18";
}

// ── Score Button Component ─────────────────────────────────────────────────
function ScoreBtn({
  label, value, current, onClick, color,
}: {
  label: string; value: ScoreLevel; current: ScoreLevel;
  onClick: (v: ScoreLevel) => void; color: string;
}) {
  const isActive = current === value;
  return (
    <button
      type="button"
      onClick={() => onClick(value)}
      className={`flex-1 py-2.5 rounded-xl text-sm font-medium transition-all ${
        isActive
          ? "text-white shadow-sm scale-[1.02]"
          : "bg-gray-50 text-gray-600 hover:bg-gray-100"
      }`}
      style={isActive ? { backgroundColor: color } : {}}
    >
      {label}
    </button>
  );
}

// ── Observation Row ────────────────────────────────────────────────────────
function ObsRow({
  icon: Icon, title, prompt, field, state, onChange, color,
}: {
  icon: any; title: string; prompt: string;
  field: keyof Omit<ObservationState, "feeding_concerns" | "feeding_notes" | "startles">;
  state: ObservationState; onChange: (f: any, v: ScoreLevel) => void; color: string;
}) {
  return (
    <div className="py-4 border-b border-gray-100 last:border-0">
      <div className="flex items-center gap-2 mb-1.5">
        <div className="p-1.5 rounded-lg" style={{ backgroundColor: `${color}18` }}>
          <Icon className="w-4 h-4" style={{ color }} />
        </div>
        <span className="text-sm font-semibold text-gray-800">{title}</span>
      </div>
      <p className="text-xs text-gray-500 mb-3 ml-8">{prompt}</p>
      <div className="flex gap-2">
        <ScoreBtn label="✓ Yes" value="yes" current={state[field]} onClick={v => onChange(field, v)} color="#10B981" />
        <ScoreBtn label="◑ Partial" value="partial" current={state[field]} onClick={v => onChange(field, v)} color="#F59E0B" />
        <ScoreBtn label="✗ No" value="no" current={state[field]} onClick={v => onChange(field, v)} color="#EF4444" />
      </div>
    </div>
  );
}

// ── Main Component ─────────────────────────────────────────────────────────
export default function InfantAssessment() {
  const navigate  = useNavigate();
  const location  = useLocation();

  const routeState = (location.state as InfantScreeningLocationState | null) || null;
  const session = getAuthSession();

  const storedChildId = normalizeStoredValue(sessionStorage.getItem("screeningChildId"));
  const storedAgeMonths = parseOptionalNumber(
    normalizeStoredValue(sessionStorage.getItem("screeningChildAge"))
  );
  const resolvedChildId = normalizeStoredValue(routeState?.childId || storedChildId);
  const resolvedWorkerId = normalizeStoredValue(
    routeState?.workerId || session?.user_id || localStorage.getItem("worker_id")
  );
  const resolvedAgeMonthsRaw = parseOptionalNumber(routeState?.ageMonths) ?? storedAgeMonths;
  const resolvedAgeMonths =
    resolvedAgeMonthsRaw !== null ? Math.max(0, Math.min(18, Math.round(resolvedAgeMonthsRaw))) : null;
  const resolvedLat = parseOptionalNumber(routeState?.lat) ?? 17.38;
  const resolvedLng = parseOptionalNumber(routeState?.lng) ?? 78.48;
  const resolvedEcdChildId = normalizeStoredValue(routeState?.ecdChildId || null);

  const [obs, setObs] = useState<ObservationState>({
    social_smile: null, eye_contact: null, visual_tracking: null,
    sound_response: null, startles: null, motor_milestone: null,
    vocalization: null, feeding_concerns: false, feeding_notes: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<any>(null);

  const ageGroup   = getAgeGroup(resolvedAgeMonths ?? 6);
  const prompts    = AGE_PROMPTS[ageGroup];
  const answered   = Object.entries(obs)
    .filter(([k]) => !["feeding_concerns", "feeding_notes", "startles"].includes(k))
    .filter(([, v]) => v !== null).length;
  const totalItems = 6;
  const progress   = Math.round((answered / totalItems) * 100);

  const setField = (field: any, value: ScoreLevel) => {
    setObs(prev => ({ ...prev, [field]: value }));
  };

  const handleSubmit = async () => {
    if (answered < 4) {
      toast.warning("Please answer at least 4 observations before submitting.");
      return;
    }
    if (!resolvedChildId) {
      toast.error("Child not selected. Please choose a child and try again.");
      navigate("/screening/new");
      return;
    }
    if (!resolvedWorkerId) {
      toast.error("Worker session missing. Please login again.");
      navigate("/login");
      return;
    }
    if (resolvedAgeMonths === null) {
      toast.error("Child age missing. Please restart screening from child profile.");
      navigate("/screening/new");
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        child_id:    resolvedChildId,
        worker_id:   resolvedWorkerId,
        age_months:  resolvedAgeMonths,
        capture_lat: resolvedLat,
        capture_lng: resolvedLng,
        ecd_child_id: resolvedEcdChildId || null,
        observation: {
          social_smile_response:    obs.social_smile   !== null ? SCORE_MAP[obs.social_smile]   : null,
          eye_contact_quality:      obs.eye_contact    !== null ? SCORE_MAP[obs.eye_contact]    : null,
          visual_tracking_response: obs.visual_tracking !== null ? SCORE_MAP[obs.visual_tracking] : null,
          sound_response:           obs.sound_response !== null ? SCORE_MAP[obs.sound_response] : null,
          startles_to_loud_sound:   obs.startles,
          motor_milestone_score:    obs.motor_milestone !== null ? SCORE_MAP[obs.motor_milestone] : null,
          vocalization_score:       obs.vocalization   !== null ? SCORE_MAP[obs.vocalization]   : null,
          feeding_concerns:         obs.feeding_concerns,
          feeding_notes:            obs.feeding_notes || null,
        },
      };

      const res = await fetch(`${BASE}/api/screening/infant-assess`, {
        method:  "POST",
        headers: { "Content-Type": "application/json" },
        body:    JSON.stringify(payload),
      });

      if (!res.ok) throw new Error(`Error ${res.status}`);
      const data = await res.json();
      setResult(data);
    } catch (e: any) {
      toast.error("Assessment failed. Please check connection and try again.");
      console.error(e);
    } finally {
      setSubmitting(false);
    }
  };

  // ── Results view ──────────────────────────────────────────────────────
  if (result) {
    const cat = result.final_category;
    const color = cat === "HIGH_RISK" ? "#EF4444" : cat === "MEDIUM_RISK" ? "#F59E0B" : "#10B981";
    const bgColor = cat === "HIGH_RISK" ? "#FEF2F2" : cat === "MEDIUM_RISK" ? "#FFFBEB" : "#F0FDF4";
    const label = cat === "HIGH_RISK" ? "High Risk" : cat === "MEDIUM_RISK" ? "Medium Risk" : "Low Risk";

    return (
      <div className="min-h-screen bg-gray-50 pb-10">
        <PageHeader title="Assessment Result" showBack />
        <div className="px-4 mt-4 space-y-4">

          {/* Result banner */}
          <div className="rounded-2xl p-5 text-center" style={{ backgroundColor: bgColor, borderColor: color, border: `2px solid ${color}` }}>
            <div className="text-4xl mb-2">{cat === "HIGH_RISK" ? "⚠️" : cat === "MEDIUM_RISK" ? "📋" : "✅"}</div>
            <div className="text-xl font-bold mb-1" style={{ color }}>{label}</div>
            <div className="text-sm text-gray-600">{result.risk_summary}</div>
            <div className="text-xs text-gray-400 mt-2">
              Confidence: {result.confidence} · Method: {result.assessment_method}
            </div>
          </div>

          {/* Domain breakdown */}
          {result.domain_breakdown?.length > 0 && (
            <Card>
              <CardContent className="p-4">
                <p className="font-semibold text-sm mb-3">Domain Scores</p>
                <div className="space-y-2">
                  {result.domain_breakdown.map((d: any, i: number) => {
                    const c = d.status === "Good" ? "#10B981" : d.status === "Borderline" ? "#F59E0B" : "#EF4444";
                    return (
                      <div key={i}>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="text-gray-700">{d.domain}</span>
                          <span className="font-semibold" style={{ color: c }}>{d.status}</span>
                        </div>
                        <div className="h-1.5 bg-gray-100 rounded-full">
                          <div className="h-full rounded-full" style={{ width: `${d.score}%`, backgroundColor: c }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Key concerns */}
          {result.top_reasons?.length > 0 && (
            <Card>
              <CardContent className="p-4">
                <p className="font-semibold text-sm mb-3 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-500" />
                  Key Observations
                </p>
                <ul className="space-y-1.5">
                  {result.top_reasons.map((r: string, i: number) => (
                    <li key={i} className="text-xs text-gray-600 flex gap-2">
                      <span className="text-amber-500 mt-0.5">•</span>{r}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}

          {/* Telugu recommendations */}
          {result.recommendations_worker_te && (
            <Card>
              <CardContent className="p-4">
                <p className="font-semibold text-sm mb-2">Worker Guidance (Telugu)</p>
                <p className="text-sm text-gray-700 leading-relaxed">{result.recommendations_worker_te}</p>
              </CardContent>
            </Card>
          )}

          {result.recommendations_parent_te && (
            <Card>
              <CardContent className="p-4">
                <p className="font-semibold text-sm mb-2">Parent Guidance (Telugu)</p>
                <p className="text-sm text-gray-700 leading-relaxed">{result.recommendations_parent_te}</p>
              </CardContent>
            </Card>
          )}

          {/* Age milestones */}
          {result.age_appropriate_milestones?.length > 0 && (
            <Card>
              <CardContent className="p-4">
                <p className="font-semibold text-sm mb-3 flex items-center gap-2">
                  <Baby className="w-4 h-4 text-blue-500" />
                  Expected Milestones for This Age
                </p>
                <ul className="space-y-1.5">
                  {result.age_appropriate_milestones.map((m: string, i: number) => (
                    <li key={i} className="text-xs text-gray-600 flex gap-2">
                      <CheckCircle className="w-3 h-3 text-green-400 mt-0.5 flex-shrink-0" />{m}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}

          <Button onClick={() => navigate(-1)} className="w-full">
            Back to Child Profile
          </Button>
        </div>
      </div>
    );
  }

  // ── Observation form ───────────────────────────────────────────────────
  return (
    <div className="min-h-screen bg-gray-50 pb-10">
      <PageHeader title="Infant Assessment" showBack />

      <div className="px-4 mt-4 space-y-4">

        {/* Age badge */}
        <div className="bg-blue-50 rounded-2xl p-4 flex items-center gap-3">
          <Baby className="w-8 h-8 text-blue-500" />
          <div>
            <p className="font-semibold text-gray-900">
              {resolvedAgeMonths ?? "?"} months old — Age group {ageGroup}
            </p>
            <p className="text-xs text-gray-500">Observe child response to each prompt below</p>
          </div>
        </div>

        {/* Progress */}
        <div>
          <div className="flex justify-between text-xs text-gray-500 mb-1">
            <span>Progress</span>
            <span>{answered} / {totalItems} observed</span>
          </div>
          <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
            <div
              className="h-full bg-indigo-500 rounded-full transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>

        {/* Observation rows */}
        <Card>
          <CardContent className="p-4 divide-y divide-gray-100">
            <ObsRow
              icon={Smile} title="Social & Emotional" color="#10B981"
              prompt={prompts.social_smile} field="social_smile" state={obs} onChange={setField}
            />
            <ObsRow
              icon={Eye} title="Eye Contact" color="#6366F1"
              prompt={prompts.eye_contact} field="eye_contact" state={obs} onChange={setField}
            />
            <ObsRow
              icon={Eye} title="Visual Tracking" color="#8B5CF6"
              prompt={prompts.visual_tracking} field="visual_tracking" state={obs} onChange={setField}
            />
            <ObsRow
              icon={Ear} title="Hearing & Sound Response" color="#F59E0B"
              prompt={prompts.sound_response} field="sound_response" state={obs} onChange={setField}
            />
            <ObsRow
              icon={Activity} title="Motor Milestones" color="#EF4444"
              prompt={prompts.motor_milestone} field="motor_milestone" state={obs} onChange={setField}
            />
            <ObsRow
              icon={MessageSquare} title="Vocalization & Communication" color="#14B8A6"
              prompt={prompts.vocalization} field="vocalization" state={obs} onChange={setField}
            />
          </CardContent>
        </Card>

        {/* Feeding concerns */}
        <Card>
          <CardContent className="p-4">
            <div className="flex items-center justify-between">
              <p className="text-sm font-semibold text-gray-700">Feeding Concerns?</p>
              <button
                type="button"
                onClick={() => setObs(p => ({ ...p, feeding_concerns: !p.feeding_concerns }))}
                className={`w-12 h-6 rounded-full transition-colors ${obs.feeding_concerns ? "bg-red-400" : "bg-gray-300"}`}
              >
                <div className={`w-5 h-5 bg-white rounded-full shadow transition-transform mx-0.5 ${obs.feeding_concerns ? "translate-x-6" : ""}`} />
              </button>
            </div>
            {obs.feeding_concerns && (
              <textarea
                className="mt-3 w-full text-sm border border-gray-200 rounded-xl p-3 resize-none"
                rows={2}
                placeholder="Describe feeding concerns..."
                value={obs.feeding_notes}
                onChange={e => setObs(p => ({ ...p, feeding_notes: e.target.value }))}
              />
            )}
          </CardContent>
        </Card>

        {/* Submit */}
        <Button
          onClick={handleSubmit}
          disabled={submitting || answered < 4}
          className="w-full"
          size="lg"
        >
          {submitting ? (
            <span className="flex items-center gap-2">
              <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              Analyzing...
            </span>
          ) : (
            <span className="flex items-center gap-2">
              Generate Assessment
              <ChevronRight className="w-5 h-5" />
            </span>
          )}
        </Button>

        {answered < 4 && (
          <p className="text-xs text-center text-gray-400 flex items-center justify-center gap-1">
            <Info className="w-3 h-3" />
            Answer at least 4 observations to submit
          </p>
        )}
      </div>
    </div>
  );
}
