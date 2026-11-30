"use client";

import React, { useState } from "react";
import { API_BASE_URL } from "../config/api";
import {
  AnalysisResponse,
  ExtractionResponse,
  NextStepItem,
} from "../types/biomarker";
import { ExplanationData } from "./BilingualExplainer";

interface NextStepsPanelProps {
  analysis: AnalysisResponse;
  patientInfo?: ExtractionResponse["patient_info"];
  explanation?: ExplanationData | null;
}

const TIER_STYLES: Record<
  NextStepItem["tier"],
  { icon: string; badgeClass: string; borderClass: string }
> = {
  "Seek prompt medical advice": {
    icon: "🚨",
    badgeClass: "bg-rose-100 text-rose-900 border-rose-300",
    borderClass: "border-rose-300 bg-rose-50/40",
  },
  "Discuss with a doctor soon": {
    icon: "⚠️",
    badgeClass: "bg-amber-100 text-amber-900 border-amber-300",
    borderClass: "border-amber-200 bg-amber-50/30",
  },
  "Routine follow-up": {
    icon: "📋",
    badgeClass: "bg-sky-100 text-sky-900 border-sky-300",
    borderClass: "border-slate-200 bg-white",
  },
};

function buildTeleconsultText(
  analysis: AnalysisResponse,
  patientInfo?: ExtractionResponse["patient_info"]
): string {
  const lines: string[] = [
    "HEALTHSPAN PASSPORT — TELECONSULT SUMMARY (Screening & Navigation Support Only)",
    `Age / Sex: ${analysis.chronological_age} yrs / ${analysis.patient_gender || patientInfo?.gender || "Unspecified"}`,
  ];
  if (patientInfo?.report_date) {
    lines.push(`Report Date: ${patientInfo.report_date}`);
  }
  if (analysis.phenoage?.is_valid && analysis.phenoage.phenoage !== null) {
    const accel = analysis.phenoage.age_acceleration;
    const accelStr = accel !== null ? ` (${accel > 0 ? "+" : ""}${accel.toFixed(1)} yrs)` : "";
    lines.push(`Levine PhenoAge Estimate: ${analysis.phenoage.phenoage.toFixed(1)} yrs${accelStr}`);
  } else if (analysis.phenoage?.missing_markers?.length) {
    lines.push(
      `Biological Age (PhenoAge): Incomplete — missing ${analysis.phenoage.missing_markers.join(", ")}`
    );
  }

  const steps = analysis.next_steps || [];
  lines.push("");
  if (steps.length === 0) {
    lines.push("Next Steps: No escalated screening thresholds or missing PhenoAge markers flagged.");
  } else {
    lines.push("Prioritized Next Steps:");
    steps.forEach((step, idx) => {
      lines.push(
        `${idx + 1}. [${step.tier}] ${step.title} (Observed: ${step.observed_value}) — Specialist: ${step.specialist_type}. Retest: ${step.retest_window}`
      );
      step.questions_for_doctor.slice(0, 3).forEach((q) => {
        lines.push(`   - Q: ${q}`);
      });
    });
  }

  lines.push("");
  lines.push(
    "Disclaimer: Informational screening support only — not a medical diagnosis. Confirm any clinical decisions with a licensed doctor."
  );
  return lines.join("\n");
}

export const NextStepsPanel: React.FC<NextStepsPanelProps> = ({
  analysis,
  patientInfo,
  explanation,
}) => {
  const [copiedSummary, setCopiedSummary] = useState(false);
  const [shareStatus, setShareStatus] = useState<string | null>(null);
  const [exportingPdf, setExportingPdf] = useState(false);
  const [exportingFhir, setExportingFhir] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const steps = analysis.next_steps || [];
  const safetyText =
    analysis.emergency_safety_text ||
    "Seek emergency medical care immediately if you experience chest pain, severe breathlessness, or confusion.";

  const buildPayload = () => ({
    patient_info: patientInfo || {
      age: analysis.chronological_age,
      gender: analysis.patient_gender,
    },
    chronological_age: analysis.chronological_age,
    patient_gender: analysis.patient_gender,
    phenoage: analysis.phenoage,
    biomarkers: analysis.normalized_biomarkers,
    risk_flags: analysis.risk_flags,
    next_steps: steps,
    questions_for_doctor:
      explanation?.questions_for_doctor_en ||
      steps.flatMap((s) => s.questions_for_doctor).slice(0, 3),
    population_caveat: analysis.population_caveat,
  });

  const handleCopySummary = async () => {
    const text = buildTeleconsultText(analysis, patientInfo);
    try {
      await navigator.clipboard.writeText(text);
      setCopiedSummary(true);
      setShareStatus("Teleconsult summary copied to clipboard.");
      setTimeout(() => {
        setCopiedSummary(false);
        setShareStatus(null);
      }, 2500);
    } catch {
      setShareStatus("Clipboard copy blocked by browser; try downloading the 1-page PDF.");
    }
  };

  const handleShareSummary = async () => {
    const text = buildTeleconsultText(analysis, patientInfo);
    if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
      try {
        await navigator.share({
          title: "Healthspan Passport — Teleconsult Summary",
          text,
        });
        setShareStatus("Shared teleconsult summary.");
        return;
      } catch (err) {
        if (err instanceof Error && err.name === "AbortError") return;
      }
    }
    await handleCopySummary();
  };

  const handleDownloadPdf = async () => {
    setExportingPdf(true);
    setExportError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/export/pdf`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) throw new Error("Failed to generate 1-page clinician PDF.");
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "Healthspan_Passport_Teleconsult_Summary.pdf";
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "PDF export failed.");
    } finally {
      setExportingPdf(false);
    }
  };

  const handleDownloadFhir = async () => {
    setExportingFhir(true);
    setExportError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/api/export/fhir`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildPayload()),
      });
      if (!res.ok) throw new Error("Failed to generate FHIR R4 JSON.");
      const data = await res.json();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "Healthspan_Passport_FHIR_R4_Bundle.json";
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "FHIR export failed.");
    } finally {
      setExportingFhir(false);
    }
  };

  return (
    <section
      className="my-6 rounded-xl border border-slate-200 bg-white p-4 sm:p-6 shadow-sm space-y-5"
      aria-label="Your next steps"
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
        <div>
          <h3 className="text-lg font-bold text-slate-900">Your next steps</h3>
          <p className="text-xs text-slate-500">
            Deterministic guideline navigation based only on your confirmed values — screening support, not a diagnosis.
          </p>
        </div>
        <span className="self-start sm:self-auto text-[11px] font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
          {steps.length} {steps.length === 1 ? "item" : "items"} prioritized
        </span>
      </div>

      {/* Mandatory Safety Warning */}
      <div
        role="note"
        className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-900 flex items-start gap-2"
      >
        <span aria-hidden="true" className="text-base leading-none mt-0.5">
          🚨
        </span>
        <div>
          <span className="font-semibold">Urgent symptom safety notice: </span>
          <span>{safetyText}</span>
        </div>
      </div>

      {/* Step Cards */}
      {steps.length === 0 ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-900">
          <span className="font-semibold">✅ Routine baseline: </span>
          None of your confirmed values cross an escalated screening threshold, and all 9 biological-age markers are confirmed. Share this summary at your next routine checkup.
        </div>
      ) : (
        <div className="space-y-4">
          {steps.map((step) => {
            const style = TIER_STYLES[step.tier] || TIER_STYLES["Routine follow-up"];
            return (
              <article
                key={`${step.rule_id}-${step.observed_value}`}
                className={`rounded-lg border p-4 space-y-3 ${style.borderClass}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 text-xs font-bold px-2.5 py-1 rounded-full border ${style.badgeClass}`}
                    >
                      <span aria-hidden="true">{style.icon}</span>
                      <span>{step.tier}</span>
                    </span>
                    <h4 className="text-sm font-bold text-slate-900">{step.title}</h4>
                  </div>
                  <span className="text-xs font-mono font-semibold px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-800">
                    {step.observed_value}
                  </span>
                </div>

                <p className="text-xs sm:text-sm text-slate-700 leading-relaxed">
                  {step.why}
                </p>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs bg-white/80 rounded-md p-3 border border-slate-200/80">
                  <div>
                    <span className="font-semibold text-slate-900 block">Who to see</span>
                    <span className="text-slate-700">{step.specialist_type}</span>
                  </div>
                  <div>
                    <span className="font-semibold text-slate-900 block">Suggested retest window</span>
                    <span className="text-slate-700">{step.retest_window}</span>
                  </div>
                </div>

                <div>
                  <p className="text-xs font-semibold text-slate-900 mb-1">
                    Questions to ask your doctor
                  </p>
                  <ul className="list-disc pl-5 space-y-1 text-xs text-slate-700">
                    {step.questions_for_doctor.map((q, idx) => (
                      <li key={idx}>{q}</li>
                    ))}
                  </ul>
                </div>

                <div className="pt-1 text-[11px] text-slate-500">
                  Source:{" "}
                  <a
                    href={step.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-blue-700 hover:underline font-medium"
                  >
                    {step.source_name} ↗
                  </a>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Client-Side Teleconsult-Ready Summary Bar */}
      <div className="rounded-lg border border-indigo-200 bg-indigo-50/50 p-4 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h4 className="text-sm font-bold text-slate-900">
              Teleconsult-ready summary
            </h4>
            <p className="text-xs text-slate-600">
              Prepared client-side so you can share your confirmed markers and questions during a doctor or teleconsult visit.
            </p>
          </div>
          <a
            href="https://esanjeevani.mohfw.gov.in/"
            target="_blank"
            rel="noopener noreferrer"
            className="self-start sm:self-auto text-xs font-semibold text-indigo-800 bg-white border border-indigo-200 hover:bg-indigo-100 px-3 py-1.5 rounded transition-colors"
          >
            eSanjeevani OPD (MoHFW India) ↗
          </a>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleShareSummary}
            className="flex-1 sm:flex-none bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold px-3.5 py-2 rounded transition-colors"
          >
            {copiedSummary ? "✓ Summary Copied" : "Share / Copy Teleconsult Summary"}
          </button>
          <button
            type="button"
            onClick={handleCopySummary}
            className="flex-1 sm:flex-none bg-white hover:bg-slate-100 text-slate-800 border border-slate-300 text-xs font-semibold px-3.5 py-2 rounded transition-colors"
          >
            {copiedSummary ? "✓ Copied Text" : "Copy Text"}
          </button>
          <button
            type="button"
            onClick={handleDownloadPdf}
            disabled={exportingPdf}
            className="flex-1 sm:flex-none bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold px-3.5 py-2 rounded transition-colors disabled:opacity-50"
          >
            {exportingPdf ? "Preparing PDF..." : "Download Doctor PDF"}
          </button>
          <button
            type="button"
            onClick={handleDownloadFhir}
            disabled={exportingFhir}
            className="flex-1 sm:flex-none bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold px-3.5 py-2 rounded transition-colors disabled:opacity-50"
          >
            {exportingFhir ? "Packaging FHIR..." : "Download FHIR R4"}
          </button>
        </div>

        {shareStatus && <p className="text-xs text-indigo-800 font-medium">{shareStatus}</p>}
        {exportError && <p className="text-xs text-rose-700 font-medium">{exportError}</p>}
      </div>
    </section>
  );
};

export default NextStepsPanel;
