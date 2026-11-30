"use client";

import React, { useState } from "react";
import { ExtractionResponse, AnalysisResponse } from "../types/biomarker";
import { UploadSection } from "../components/UploadSection";
import { PatientSummary } from "../components/PatientSummary";
import { ConfirmationTable } from "../components/ConfirmationTable";
import { PhenoAgeCard } from "../components/PhenoAgeCard";
import { RiskFlagsSection } from "../components/RiskFlagsSection";
import WhatIfSimulator from "../components/WhatIfSimulator";
import TrendsView from "../components/TrendsView";
import BilingualExplainer, { ExplanationData } from "../components/BilingualExplainer";
import ClinicianHandoff from "../components/ClinicianHandoff";
import AICompanion from "../components/AICompanion";
import ConsentToggle from "../components/ConsentToggle";
import { BackendStatusChip } from "../components/BackendStatusChip";
import NextStepsPanel from "../components/NextStepsPanel";
import { API_BASE_URL } from "../config/api";
import AppShell, { ViewId } from "../components/AppShell";
import PageHeading from "../components/PageHeading";

// Every view stays mounted (just hidden) so uploads, edits and chat state survive navigation.
function View({ id, active, children }: { id: ViewId; active: ViewId; children: React.ReactNode }) {
  return (
    <div hidden={active !== id} className="space-y-6">
      {children}
    </div>
  );
}

function EmptyState({
  title,
  body,
  onCta,
}: {
  title: string;
  body: string;
  onCta?: () => void;
}) {
  return (
    <div className="hs-card p-8 text-center">
      <h2 className="text-[17px] font-bold text-slate-900">{title}</h2>
      <p className="mx-auto mt-2 max-w-md text-[13px] text-slate-500">{body}</p>
      {onCta && (
        <button type="button" onClick={onCta} className="hs-btn-primary mt-5">
          Upload a report
        </button>
      )}
    </div>
  );
}

export default function Home() {
  const [extractedData, setExtractedData] = useState<ExtractionResponse | null>(null);
  const [isSyntheticSample, setIsSyntheticSample] = useState<boolean>(false);
  const [analysisData, setAnalysisData] = useState<AnalysisResponse | null>(null);
  const [explanation, setExplanation] = useState<ExplanationData | null>(null);
  const [isExplaining, setIsExplaining] = useState<boolean>(false);
  const [allowCloudLlm, setAllowCloudLlm] = useState<boolean>(false);
  const [cloudCallCount, setCloudCallCount] = useState<number>(0);
  const [sessionResetKey, setSessionResetKey] = useState<number>(0);
  const [deviceDeletedNotice, setDeviceDeletedNotice] = useState<boolean>(false);
  const [view, setView] = useState<ViewId>("overview");

  const handleReset = () => {
    setExtractedData(null);
    setIsSyntheticSample(false);
    setAnalysisData(null);
    setExplanation(null);
  };

  const handleDeleteAllOnDevice = () => {
    if (typeof window !== "undefined") {
      window.localStorage.clear();
    }
    setExtractedData(null);
    setIsSyntheticSample(false);
    setAnalysisData(null);
    setExplanation(null);
    setAllowCloudLlm(false);
    setCloudCallCount(0);
    setSessionResetKey((k) => k + 1);
    setDeviceDeletedNotice(true);
    setTimeout(() => setDeviceDeletedNotice(false), 4000);
  };

  const fetchExplanation = async (analysis: AnalysisResponse) => {
    setIsExplaining(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/explain`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chronological_age: analysis.chronological_age,
          patient_gender: analysis.patient_gender,
          phenoage: analysis.phenoage.phenoage,
          age_acceleration: analysis.phenoage.age_acceleration,
          risk_flags: analysis.risk_flags,
          biomarkers: analysis.normalized_biomarkers,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setExplanation(data);
      }
    } catch (err) {
      console.error("Failed to generate bilingual explanation:", err);
    } finally {
      setIsExplaining(false);
    }
  };

  const handleAnalysisSuccess = (analysis: AnalysisResponse) => {
    setAnalysisData(analysis);
    setView("overview");
    // Auto-generate bilingual explanation & doctor questions upon confirmation
    fetchExplanation(analysis);
  };

  // Convert normalized biomarkers to conventional clinical units for simulator sliders
  const getSimulatorInitialValues = (analysis: AnalysisResponse) => {
    const map: Record<string, number> = {};
    for (const b of analysis.normalized_biomarkers) {
      if (b.value !== null && b.value !== undefined) {
        map[b.standard_id] = b.value;
      }
    }

    // Normalized canonical units:
    // Glucose: mmol/L -> mg/dL (* 18.0182)
    // CRP: mg/dL -> mg/L (* 10.0)
    // Albumin: g/L -> g/dL (/ 10.0)
    // Creatinine: µmol/L -> mg/dL (/ 88.4)
    return {
      glucose_mg_dl: map["glucose_fasting"]
        ? Math.round(map["glucose_fasting"] * 18.0182)
        : map["glucose"]
        ? Math.round(map["glucose"] * 18.0182)
        : 110,
      crp_mg_l: map["crp"] ? Number((map["crp"] * 10.0).toFixed(1)) : 2.5,
      albumin_g_dl: map["albumin"] ? Number((map["albumin"] / 10.0).toFixed(1)) : 4.0,
      lymphocyte_pct: map["lymphocyte_pct"] ?? 28.0,
      wbc_k_ul: map["wbc"] ?? 7.8,
      rdw_pct: map["rdw"] ?? 13.5,
      creatinine_mg_dl: map["creatinine"] ? Number((map["creatinine"] / 88.4).toFixed(2)) : 0.95,
      mcv_fl: map["mcv"] ?? 89.0,
      alp_u_l: map["alp"] ?? 75.0,
    };
  };

  const goTo = (next: ViewId) => {
    setView(next);
    if (typeof window !== "undefined") window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const patientName = extractedData?.patient_info?.name ?? null;

  const privacyControls = (
    <div className="space-y-3">
      <ConsentToggle allowCloudLlm={allowCloudLlm} onChange={setAllowCloudLlm} />
      <div className="hs-card flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-4 py-3 text-xs text-slate-700">
        <span>
          <strong>Session privacy ledger:</strong> Cloud AI calls this session: {cloudCallCount}; text sent: redacted result lines only
        </span>
        <button
          type="button"
          onClick={handleDeleteAllOnDevice}
          className="self-start sm:self-auto px-3 py-1.5 rounded-md border border-rose-300 bg-white hover:bg-rose-50 text-rose-800 font-semibold transition-colors"
        >
          Delete everything on this device
        </button>
      </div>
      {deviceDeletedNotice && (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-xs text-emerald-900 font-medium"
        >
          Local device storage (saved trend history) and active session state have been cleared.
        </div>
      )}
    </div>
  );

  return (
    <AppShell
      activeView={view}
      onNavigate={goTo}
      cloudAiOn={allowCloudLlm}
      userName={patientName}
    >
      <AICompanion
        key={`companion-${sessionResetKey}`}
        analysis={analysisData}
        biomarkers={analysisData?.normalized_biomarkers ?? []}
        allowCloudLlm={allowCloudLlm}
        onEnableCloudLlm={() => setAllowCloudLlm(true)}
        onCloudCall={() => setCloudCallCount((c) => c + 1)}
      />

      {/* 01 · Overview */}
      <View id="overview" active={view}>
        <PageHeading
          title="Your health, in the bigger picture."
          subtitle="A clearer view of biomarkers, biological age and next steps."
          chip={isSyntheticSample ? "SAMPLE UI" : undefined}
        />
        <div className="hs-card flex flex-col gap-4 p-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-[18px] font-bold text-slate-900">
              {patientName ? `Welcome back, ${patientName.split(" ")[0]}` : "Welcome to Healthspan"}
            </h2>
            <p className="mt-2 max-w-xl text-[13px] text-slate-500">
              {analysisData
                ? "Your latest check-in is ready to explore. Start with the story behind your numbers."
                : "Upload a blood test report to see your biological age, preventive flags and next steps."}
            </p>
            {isSyntheticSample && (
              <span className="hs-chip hs-chip-info mt-4">Synthetic profile</span>
            )}
          </div>
          <button
            type="button"
            onClick={() => goTo(analysisData ? "handoff" : "upload")}
            className="hs-btn-primary shrink-0"
          >
            {analysisData ? "View report" : "Upload report"}
          </button>
        </div>

        {analysisData && extractedData ? (
          <>
            <PhenoAgeCard
              phenoageResult={analysisData.phenoage}
              chronologicalAge={analysisData.chronological_age}
              populationCaveat={analysisData.population_caveat}
            />
            <RiskFlagsSection riskFlags={analysisData.risk_flags} />
            <NextStepsPanel
              analysis={analysisData}
              patientInfo={extractedData.patient_info}
              explanation={explanation}
            />
          </>
        ) : (
          <EmptyState
            title="No analysis yet"
            body={
              extractedData
                ? "Confirm the extracted values on the Upload report screen to calculate your PhenoAge and risk flags."
                : "Your PhenoAge estimate, risk flags and next steps will appear here once you upload and confirm a report."
            }
            onCta={!extractedData ? () => goTo("upload") : undefined}
          />
        )}

        <div className="flex justify-end">
          <BackendStatusChip />
        </div>
        {privacyControls}
      </View>

      {/* 02 / 03 · Upload and confirmation */}
      <View id="upload" active={view}>
        <PageHeading
          title={extractedData ? "Confirm your biomarkers" : "Bring your lab report into focus"}
          subtitle={
            extractedData
              ? "Review every extracted value before calculations. Edit anything that looks off."
              : "Upload a PDF or clear photo. We extract values for you to verify before calculations."
          }
          chip={extractedData ? "NEEDS REVIEW" : undefined}
        />
        {!extractedData ? (
          <>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-teal-600">
              01 Upload &nbsp;—&nbsp; 02 Confirm &nbsp;—&nbsp; 03 Understand
            </div>
            <UploadSection
              key={`upload-${sessionResetKey}`}
              allowCloudLlm={allowCloudLlm}
              onCloudCall={() => setCloudCallCount((c) => c + 1)}
              onExtractionSuccess={(result, isDemo) => {
                setExtractedData(result);
                setIsSyntheticSample(Boolean(isDemo));
                setAnalysisData(null);
                setExplanation(null);
              }}
            />
            {privacyControls}
          </>
        ) : (
          <>
            <div className="flex justify-end">
              <button
                onClick={handleReset}
                className="hs-btn bg-slate-100 text-slate-700 hover:bg-slate-200 !py-1.5 text-xs"
              >
                ← Upload another report
              </button>
            </div>
            <PatientSummary
              patient={extractedData.patient_info}
              metadata={extractedData.extraction_metadata}
              isSyntheticDemo={isSyntheticSample}
            />
            <ConfirmationTable
              initialBiomarkers={extractedData.biomarkers}
              patient={extractedData.patient_info}
              onAnalysisSuccess={handleAnalysisSuccess}
            />
          </>
        )}
      </View>

      {/* 04 · Health trends */}
      <View id="trends" active={view}>
        <PageHeading
          title="Your trends, over time"
          subtitle="Follow biological age and key biomarkers across check-ins."
          chip="SYNTHETIC HISTORY"
        />
        <TrendsView
          key={`trends-${sessionResetKey}-${analysisData ? "live" : "demo"}`}
          currentAnalysis={
            analysisData
              ? {
                  chronologicalAge: analysisData.chronological_age,
                  phenoage: analysisData.phenoage.phenoage,
                  ageAcceleration: analysisData.phenoage.age_acceleration,
                  biomarkers: getSimulatorInitialValues(analysisData),
                }
              : undefined
          }
        />
      </View>

      {/* 05 · What-if lab */}
      <View id="whatif" active={view}>
        <PageHeading
          title="Explore what could change"
          subtitle="Adjust inputs to see how your estimated biological age responds."
          chip="SCENARIO"
        />
        {analysisData ? (
          <WhatIfSimulator
            chronologicalAge={analysisData.chronological_age}
            initialValues={getSimulatorInitialValues(analysisData)}
          />
        ) : (
          <EmptyState
            title="Confirm a report to unlock the lab"
            body="The what-if simulator starts from your confirmed biomarker values."
            onCta={() => goTo("upload")}
          />
        )}
      </View>

      {/* 06 · Clinician handoff */}
      <View id="handoff" active={view}>
        <PageHeading
          title="Take a clearer summary to your clinician"
          subtitle="A one-page summary and structured export for a more informed conversation."
          chip="SAMPLE EXPORT"
        />
        {analysisData && extractedData ? (
          <>
            <ClinicianHandoff
              analysis={analysisData}
              patientInfo={extractedData.patient_info}
              explanation={explanation}
            />
            <BilingualExplainer
              explanation={explanation}
              isLoading={isExplaining}
              onGenerate={() => fetchExplanation(analysisData)}
            />
          </>
        ) : (
          <EmptyState
            title="Nothing to hand off yet"
            body="Confirm a report to generate the one-page clinician PDF and FHIR export."
            onCta={() => goTo("upload")}
          />
        )}
      </View>
    </AppShell>
  );
}
