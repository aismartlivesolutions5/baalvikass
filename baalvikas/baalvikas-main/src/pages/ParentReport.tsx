/**
 * Parent Report Card — తల్లిదండ్రుల కార్డ్
 * ==========================================
 * Clean, Telugu-first report card for parents/caregivers.
 * Accessed from ChildDetail after a screening.
 * Supports WhatsApp share and print/screenshot.
 *
 * Route: /children/:id/parent-report
 * Navigation state: { child, latestScreening, activityPlan, workerName, centerName }
 */

import { useLocation, useNavigate, useParams } from "react-router-dom";
import { useEffect, useRef, useState } from "react";
import {
  Share2, Printer, ArrowLeft, CheckCircle2, AlertTriangle,
  AlertCircle, Baby, Heart, Calendar, MapPin, Phone, Download,
  Loader2,
} from "lucide-react";
import { getAuthSession } from "@/lib/auth";
import { ChildrenService } from "@/services";
import { toast } from "sonner";

const BASE = "http://localhost:8000";

// ── Helpers ───────────────────────────────────────────────────────────────────

/** Convert risk level to simple Telugu display */
function riskToTelugu(risk: string): {
  label: string;
  subLabel: string;
  color: string;
  bgColor: string;
  borderColor: string;
  icon: React.ReactNode;
} {
  const r = risk?.toLowerCase();
  if (r === "high" || r === "high_risk") {
    return {
      label: "వెంటనే శ్రద్ధ అవసరం",
      subLabel: "డాక్టర్‌ను కలవండి",
      color: "#DC2626",
      bgColor: "#FEF2F2",
      borderColor: "#FECACA",
      icon: <AlertCircle className="w-8 h-8 text-red-600" />,
    };
  }
  if (r === "medium" || r === "medium_risk") {
    return {
      label: "కొద్దిగా శ్రద్ధ అవసరం",
      subLabel: "కార్యకలాపాలు చేయండి",
      color: "#D97706",
      bgColor: "#FFFBEB",
      borderColor: "#FDE68A",
      icon: <AlertTriangle className="w-8 h-8 text-amber-600" />,
    };
  }
  return {
    label: "అభివృద్ధి మంచిగా ఉంది",
    subLabel: "కొనసాగించండి",
    color: "#059669",
    bgColor: "#F0FDF4",
    borderColor: "#BBF7D0",
    icon: <CheckCircle2 className="w-8 h-8 text-emerald-600" />,
  };
}

function domainLabel(domain: string): string {
  const map: Record<string, string> = {
    speech: "మాట్లాడడం",
    attention: "దృష్టి",
    hearing: "వినడం",
    expression: "భావం తెలపడం",
  };
  return map[domain] ?? domain;
}

function domainColor(score: number): string {
  if (score >= 75) return "#059669";
  if (score >= 50) return "#D97706";
  return "#DC2626";
}

function nextScreeningText(riskLevel: string): string {
  const r = riskLevel?.toLowerCase();
  if (r === "high" || r === "high_risk") return "1 నెల తర్వాత (లేదా డాక్టర్ సూచన మేరకు)";
  if (r === "medium" || r === "medium_risk") return "2 నెలల తర్వాత";
  return "3 నెలల తర్వాత";
}

// ── Main ──────────────────────────────────────────────────────────────────────

export default function ParentReport() {
  const navigate  = useNavigate();
  const location  = useLocation();
  const { id }    = useParams();
  const session   = getAuthSession();
  const cardRef   = useRef<HTMLDivElement>(null);

  const stateData = (location.state as any) ?? {};

  const [child,          setChild]          = useState<any>(stateData.child ?? null);
  const [latestScreening, setLatestScreening] = useState<any>(stateData.latestScreening ?? null);
  const [activityPlan,   setActivityPlan]   = useState<any>(stateData.activityPlan ?? null);
  const [loading,        setLoading]        = useState(!stateData.child);

  // If accessed directly (no navigation state), load the data
  useEffect(() => {
    if (stateData.child) return;
    if (!id) return;
    (async () => {
      try {
        setLoading(true);
        const { child: c, history } = await ChildrenService.getChildWithHistory(id);
        setChild(c);
        const sorted = [...history].sort(
          (a: any, b: any) => new Date(b.date).getTime() - new Date(a.date).getTime()
        );
        setLatestScreening(sorted[0] ?? null);

        // Fetch activity plan
        const res = await fetch(`${BASE}/api/children/${id}/activity-plan`, { method: "POST" });
        if (res.ok) setActivityPlan(await res.json());
      } catch (e) {
        toast.error("Report load చేయడం విఫలమైంది");
      } finally {
        setLoading(false);
      }
    })();
  }, [id]);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="w-10 h-10 border-4 border-indigo-500 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (!child || !latestScreening) {
    return (
      <div className="min-h-screen bg-gray-50 flex flex-col items-center justify-center gap-4 p-6">
        <p className="text-gray-500 text-center">స్క్రీనింగ్ డేటా అందుబాటులో లేదు</p>
        <button onClick={() => navigate(-1)} className="text-indigo-600 font-medium">వెనక్కి వెళ్ళు</button>
      </div>
    );
  }

  const risk      = riskToTelugu(latestScreening.riskLevel ?? "low");
  const domains   = activityPlan?.comparison?.domains ?? [];
  const activities = activityPlan?.activity_plan_te ?? "";
  // Parse activity lines (numbered or line-separated)
  const activityLines = activities
    .split(/\n/)
    .map((l: string) => l.trim())
    .filter((l: string) => l.length > 5)
    .slice(0, 4);

  const workerName  = stateData.workerName  ?? session?.full_name  ?? "అంగన్‌వాడీ కార్యకర్త";
  const centerName  = stateData.centerName  ?? session?.center_name ?? "";
  const awcCode     = session?.awc_code;
  const screeningDate = latestScreening?.date ?? new Date().toLocaleDateString("en-IN");
  const nextDate    = nextScreeningText(latestScreening.riskLevel);

  const [sharing, setSharing] = useState(false);

  // ── Image Share (html2canvas → Web Share API → fallback download) ─────────
  const handleWhatsAppShare = async () => {
    if (!cardRef.current) return;
    setSharing(true);
    try {
      // Dynamically load html2canvas from CDN
      if (!(window as any).html2canvas) {
        await new Promise<void>((resolve, reject) => {
          const script = document.createElement("script");
          script.src = "https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js";
          script.onload = () => resolve();
          script.onerror = () => reject(new Error("Failed to load html2canvas"));
          document.head.appendChild(script);
        });
      }

      const html2canvas = (window as any).html2canvas;
      const canvas = await html2canvas(cardRef.current, {
        scale: 2,
        useCORS: true,
        backgroundColor: "#f3f4f6",
        logging: false,
      });

      canvas.toBlob(async (blob: Blob | null) => {
        if (!blob) { toast.error("Image తయారు చేయడం విఫలమైంది"); setSharing(false); return; }

        const fileName = `baal-vikas-${child.name?.replace(/\s+/g, "-") || "report"}.png`;
        const file = new File([blob], fileName, { type: "image/png" });

        // Try Web Share API (works on mobile Chrome/Safari)
        if (navigator.canShare && navigator.canShare({ files: [file] })) {
          try {
            await navigator.share({
              title: "బాల్ వికాస్ — స్క్రీనింగ్ నివేదిక",
              text: `${child.name} అభివృద్ధి స్క్రీనింగ్ నివేదిక — బాల్ వికాస్`,
              files: [file],
            });
            toast.success("నివేదిక పంచుకోవడం జరిగింది!");
          } catch (e: any) {
            if (e.name !== "AbortError") {
              // Share cancelled — fallback to WhatsApp text
              openWhatsAppText();
            }
          }
        } else {
          // Desktop fallback: download image + open WhatsApp text
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = fileName;
          a.click();
          URL.revokeObjectURL(url);
          toast.success("Image డౌన్‌లోడ్ అయింది! WhatsApp లో పంచుకోండి");
          setTimeout(openWhatsAppText, 1000);
        }
        setSharing(false);
      }, "image/png");

    } catch (err) {
      console.error("Share failed:", err);
      toast.error("Share విఫలమైంది — text share ప్రయత్నిస్తోంది");
      openWhatsAppText();
      setSharing(false);
    }
  };

  const openWhatsAppText = () => {
    const riskWord = risk.label;
    const acts = activityLines.slice(0, 3).map((a: string, i: number) => `${i + 1}. ${a}`).join("\n");
    const msg =
`🏥 *బాల్ వికాస్ — స్క్రీనింగ్ నివేదిక*

👶 పిల్లల పేరు: *${child.name}*
🎂 వయసు: ${child.age}
📅 స్క్రీనింగ్ తేదీ: ${screeningDate}

📊 *అభివృద్ధి స్థితి:* ${riskWord}

🏠 *ఇంట్లో చేయవలసిన కార్యకలాపాలు:*
${acts}

📅 తర్వాత స్క్రీనింగ్: ${nextDate}

🏫 ${centerName}${awcCode ? ` (AWC ${awcCode})` : ""}
👩 ${workerName}

_బాల్ వికాస్ — AI అభివృద్ధి స్క్రీనింగ్ వ్యవస్థ_`;

    const phone = child.parentPhone?.replace(/\D/g, "");
    const url = phone
      ? `https://wa.me/91${phone}?text=${encodeURIComponent(msg)}`
      : `https://wa.me/?text=${encodeURIComponent(msg)}`;
    window.open(url, "_blank");
  };

  // ── Print ─────────────────────────────────────────────────────────────────
  const handlePrint = () => window.print();

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="min-h-screen bg-gray-100">
      {/* Top bar — hidden when printing */}
      <div className="print:hidden bg-white border-b px-4 py-3 flex items-center justify-between sticky top-0 z-10">
        <button onClick={() => navigate(-1)} className="flex items-center gap-2 text-gray-600">
          <ArrowLeft className="w-5 h-5" />
          <span className="text-sm font-medium">వెనక్కి</span>
        </button>
        <h1 className="text-sm font-bold text-gray-900">తల్లిదండ్రుల కార్డ్</h1>
        <div className="flex gap-2">
          <button
            onClick={handlePrint}
            className="p-2 rounded-xl bg-gray-100 hover:bg-gray-200 transition-colors"
          >
            <Printer className="w-4 h-4 text-gray-600" />
          </button>
        </div>
      </div>

      {/* Card */}
      <div className="p-4 max-w-md mx-auto" ref={cardRef}>
        <div className="bg-white rounded-3xl shadow-lg overflow-hidden border border-gray-100">

          {/* Header strip */}
          <div className="bg-gradient-to-r from-indigo-500 to-purple-600 px-5 pt-5 pb-8">
            <div className="flex items-center justify-between mb-3">
              <div>
                <p className="text-indigo-200 text-xs font-semibold uppercase tracking-widest">బాల్ వికాస్</p>
                <p className="text-white text-xs mt-0.5">అభివృద్ధి స్క్రీనింగ్ నివేదిక</p>
              </div>
              <Heart className="w-6 h-6 text-white/60" />
            </div>

            <div className="flex items-end gap-3">
              <div className="w-14 h-14 bg-white/20 rounded-2xl flex items-center justify-center flex-shrink-0">
                <Baby className="w-7 h-7 text-white" />
              </div>
              <div>
                <h2 className="text-2xl font-bold text-white">{child.name}</h2>
                <p className="text-indigo-200 text-sm">
                  {child.age} · {child.gender === "M" ? "అబ్బాయి" : "అమ్మాయి"}
                </p>
                {child.parentName && (
                  <p className="text-indigo-300 text-xs mt-0.5">తల్లి/తండ్రి: {child.parentName}</p>
                )}
              </div>
            </div>
          </div>

          {/* Risk badge — overlaps header */}
          <div className="px-5 -mt-5">
            <div
              className="rounded-2xl p-4 border-2 shadow-md flex items-center gap-3"
              style={{
                backgroundColor: risk.bgColor,
                borderColor: risk.borderColor,
              }}
            >
              {risk.icon}
              <div>
                <p className="font-bold text-lg leading-tight" style={{ color: risk.color }}>
                  {risk.label}
                </p>
                <p className="text-sm mt-0.5" style={{ color: risk.color, opacity: 0.8 }}>
                  {risk.subLabel}
                </p>
              </div>
            </div>
          </div>

          <div className="px-5 pt-4 pb-2 space-y-5">

            {/* Date + screening info */}
            <div className="flex items-center gap-2 text-xs text-gray-400">
              <Calendar className="w-3.5 h-3.5" />
              <span>స్క్రీనింగ్: {screeningDate}</span>
            </div>

            {/* Domain scores */}
            {domains.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">
                  అభివృద్ధి రంగాలు
                </p>
                <div className="grid grid-cols-2 gap-2">
                  {domains.map((d: any) => (
                    <div
                      key={d.domain}
                      className="rounded-xl p-3 text-center"
                      style={{
                        backgroundColor: `${domainColor(d.current_score)}14`,
                        border: `1px solid ${domainColor(d.current_score)}30`,
                      }}
                    >
                      <div
                        className="text-2xl font-bold"
                        style={{ color: domainColor(d.current_score) }}
                      >
                        {d.current_score}%
                      </div>
                      <div className="text-xs text-gray-600 mt-0.5 font-medium">
                        {domainLabel(d.domain)}
                      </div>
                      {/* Simple dot indicator */}
                      <div
                        className="w-2 h-2 rounded-full mx-auto mt-1.5"
                        style={{ backgroundColor: domainColor(d.current_score) }}
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Home activities */}
            {activityLines.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">
                  🏠 ఇంట్లో చేయవలసిన కార్యకలాపాలు
                </p>
                <div className="space-y-2.5">
                  {activityLines.map((activity: string, i: number) => (
                    <div
                      key={i}
                      className="flex gap-3 bg-amber-50 rounded-xl p-3 border border-amber-100"
                    >
                      <div className="w-6 h-6 bg-amber-400 rounded-full flex items-center justify-center flex-shrink-0 text-white text-xs font-bold">
                        {i + 1}
                      </div>
                      <p className="text-sm text-gray-700 leading-relaxed">{activity.replace(/^\d+[\.\)]\s*/, "")}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Next screening */}
            <div className="bg-indigo-50 rounded-xl p-3 border border-indigo-100 flex items-center gap-3">
              <Calendar className="w-5 h-5 text-indigo-500 flex-shrink-0" />
              <div>
                <p className="text-xs text-indigo-500 font-semibold">తర్వాత స్క్రీనింగ్</p>
                <p className="text-sm font-bold text-indigo-700">{nextDate}</p>
              </div>
            </div>

            {/* Emergency note for high risk */}
            {(latestScreening.riskLevel === "high" || latestScreening.riskLevel === "high_risk") && (
              <div className="bg-red-50 rounded-xl p-3 border border-red-100 flex items-start gap-2">
                <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
                <p className="text-sm text-red-700">
                  దయచేసి వెంటనే సమీపంలోని PHC లేదా డాక్టర్‌ను సంప్రదించండి.
                </p>
              </div>
            )}

          </div>

          {/* Footer */}
          <div className="border-t border-gray-100 px-5 py-4 bg-gray-50">
            <div className="flex items-center justify-between text-xs text-gray-500">
              <div>
                <p className="font-semibold text-gray-700">{workerName}</p>
                {centerName && <p>{centerName}{awcCode ? ` · AWC ${awcCode}` : ""}</p>}
              </div>
              <div className="text-right">
                {child.parentPhone && (
                  <div className="flex items-center gap-1 justify-end">
                    <Phone className="w-3 h-3" />
                    <span>{child.parentPhone}</span>
                  </div>
                )}
                {child.address && (
                  <div className="flex items-center gap-1 justify-end mt-0.5">
                    <MapPin className="w-3 h-3" />
                    <span>{child.address}</span>
                  </div>
                )}
              </div>
            </div>
            <p className="text-xs text-center text-gray-400 mt-2">
              బాల్ వికాస్ AI అభివృద్ధి స్క్రీనింగ్ — ప్రభుత్వ ICDS పైలట్
            </p>
          </div>
        </div>

        {/* WhatsApp share button — below card, hidden when printing */}
        <div className="print:hidden mt-4 space-y-3">
          <button
            onClick={handleWhatsAppShare}
            disabled={sharing}
            className="w-full flex items-center justify-center gap-3 bg-green-500 hover:bg-green-600 disabled:opacity-70 text-white font-bold py-4 rounded-2xl shadow-lg transition-colors"
          >
            {sharing ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" />
                Image తయారు చేస్తోంది...
              </>
            ) : (
              <>
                <svg className="w-6 h-6" viewBox="0 0 24 24" fill="currentColor">
                  <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z" />
                </svg>
                కార్డ్ Image గా WhatsApp పంపండి
              </>
            )}
          </button>

          <button
            onClick={handlePrint}
            className="w-full flex items-center justify-center gap-2 border-2 border-gray-300 text-gray-600 font-medium py-3.5 rounded-2xl hover:bg-gray-50 transition-colors"
          >
            <Printer className="w-5 h-5" />
            ముద్రించు / Screenshot తీయండి
          </button>
        </div>

        <p className="print:hidden text-center text-xs text-gray-400 mt-4 pb-8">
          మొబైల్‌లో: నేరుగా WhatsApp లో Image పంపుతుంది · PC లో: Image డౌన్‌లోడ్ అవుతుంది
        </p>
      </div>

      {/* Print styles */}
      <style>{`
        @media print {
          body { margin: 0; background: white; }
          .print\\:hidden { display: none !important; }
          @page { margin: 10mm; }
        }
      `}</style>
    </div>
  );
}``