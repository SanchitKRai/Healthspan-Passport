import os
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from app.schemas.biomarker import (
    ExtractionResponse,
    AnalysisRequest,
    AnalysisResponse,
    PhenoAgeResult,
    RiskFlagItem,
    BiomarkerItem,
    ExplanationRequest,
    ExplanationResponse,
    ClinicalExportRequest,
    NextStepsRequest,
    NextStepsResponse,
)
from app.extraction.extractor import MAX_UPLOAD_BYTES, extract_text_from_file
from app.llm.client import extract_biomarkers_with_llm, prepare_outbound_extraction_text
from app.llm.chat import ChatRequest, ChatResponse, answer_health_question
from app.core.normalizer import normalize_biomarker
from app.core.phenoage import calculate_phenoage, evaluate_risk_flags
from app.core.next_steps import compute_next_steps, get_emergency_safety_text
from app.core.explainer import generate_bilingual_explanation
from app.core.exporter import generate_clinician_pdf, generate_fhir_bundle

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("healthspan-api")

app = FastAPI(
    title="Healthspan Passport API",
    description="Laboratory biomarker extraction and preventive health analytics API",
    version="1.0.0",
)

DEFAULT_LOCALHOST_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


def get_cors_settings() -> Dict[str, Any]:
    """Read comma-separated CORS_ORIGINS (default localhost-only; no wildcard '*') and optional ALLOW_ORIGIN_REGEX."""
    raw_origins = os.getenv("CORS_ORIGINS", "")
    parsed = [o.strip().rstrip("/") for o in raw_origins.split(",") if o.strip() and o.strip() != "*"]
    origins = parsed if parsed else list(DEFAULT_LOCALHOST_ORIGINS)
    origin_regex = os.getenv("ALLOW_ORIGIN_REGEX", "").strip() or None
    return {"allow_origins": origins, "allow_origin_regex": origin_regex}


_cors = get_cors_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors["allow_origins"],
    allow_origin_regex=_cors["allow_origin_regex"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Directory for sample reports. Hosts such as Render deploy only the backend/ folder, so a copy
# of the samples ships inside backend/ and is preferred; the repo-level data/ copy is the fallback
# for local development. SAMPLE_REPORTS_DIR (env) overrides both.
BACKEND_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_ROOT.parent


def _resolve_sample_reports_dir() -> Path:
    override = os.getenv("SAMPLE_REPORTS_DIR", "").strip()
    candidates = [Path(override)] if override else []
    candidates += [BACKEND_ROOT / "sample_reports", REPO_ROOT / "data" / "sample_reports"]
    for candidate in candidates:
        if candidate.is_dir() and any(candidate.iterdir()):
            return candidate
    return candidates[0]


SAMPLE_REPORTS_DIR = _resolve_sample_reports_dir()


@app.get("/api/health")
def health_check() -> Dict[str, str]:
    return {"status": "healthy", "service": "Healthspan Passport Extraction API"}


def _extract_upload_raw_text(file: UploadFile) -> str:
    """Read uploaded file bytes, ensure underlying temp/spooled file closes, and extract raw text."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename missing from upload")

    try:
        contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    finally:
        try:
            file.file.close()
        except Exception:
            pass

    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds the 8 MB size limit.")

    file_ext = Path(file.filename).suffix.lower() or "unknown"
    logger.info("Extracting text from uploaded %s file (%d bytes)", file_ext, len(contents))
    raw_text, extract_meta = extract_text_from_file(contents, file.filename)

    if extract_meta.get("error") and not raw_text.strip():
        raise HTTPException(
            status_code=422,
            detail=f"Failed to parse uploaded {file_ext} file: {extract_meta.get('error')}"
        )
    return raw_text


@app.post("/api/extract/preview")
def preview_extract_payload(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Return the exact minimized and PII-redacted text that would be sent to OpenRouter, without calling it."""
    raw_text = _extract_upload_raw_text(file)
    outbound_text, prep_stats = prepare_outbound_extraction_text(raw_text)
    return {
        "outbound_text": outbound_text,
        "zero_lines": not bool(outbound_text.strip()),
        **prep_stats,
    }


@app.post("/api/extract", response_model=ExtractionResponse)
def extract_report(
    file: UploadFile = File(...),
    allow_cloud_llm: bool = Form(False),
) -> ExtractionResponse:
    """Upload a PDF or image blood test report and extract structured biomarker data."""
    raw_text = _extract_upload_raw_text(file)
    logger.info("Text extracted (%d chars). Calling biomarker extraction pipeline (allow_cloud_llm=%s).", len(raw_text), allow_cloud_llm)
    return extract_biomarkers_with_llm(raw_text, allow_cloud_llm=allow_cloud_llm)


@app.get("/api/sample-reports")
def list_sample_reports() -> List[Dict[str, Any]]:
    """List pre-loaded sample reports available for demo testing."""
    samples = []
    if SAMPLE_REPORTS_DIR.exists():
        for f in sorted(SAMPLE_REPORTS_DIR.iterdir()):
            if f.is_file() and f.suffix.lower() in [".pdf", ".png", ".jpg", ".jpeg"]:
                format_type = "pdf" if f.suffix.lower() == ".pdf" else "image"
                clean_name = f.stem.replace("_", " ").title()
                samples.append({
                    "id": f.stem,
                    "filename": f.name,
                    "label": clean_name,
                    "format": format_type,
                    "size_bytes": f.stat().st_size
                })
    return samples


@app.post("/api/extract-sample/{filename}/preview")
def preview_sample_report_payload(filename: str) -> Dict[str, Any]:
    """Return the exact minimized and PII-redacted text for a sample report, without calling OpenRouter."""
    file_path = SAMPLE_REPORTS_DIR / filename
    if not file_path.resolve().is_relative_to(SAMPLE_REPORTS_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Invalid file path")

    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"Sample report {filename} not found")

    raw_text, _ = extract_text_from_file(file_path.read_bytes(), filename)
    outbound_text, prep_stats = prepare_outbound_extraction_text(raw_text)
    return {
        "outbound_text": outbound_text,
        "zero_lines": not bool(outbound_text.strip()),
        **prep_stats,
    }


@app.post("/api/extract-sample/{filename}", response_model=ExtractionResponse)
def extract_sample_report(filename: str, allow_cloud_llm: bool = False) -> ExtractionResponse:
    """Extract biomarkers directly from one of the pre-loaded synthetic sample reports."""
    file_path = SAMPLE_REPORTS_DIR / filename
    if not file_path.resolve().is_relative_to(SAMPLE_REPORTS_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Invalid file path")

    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"Sample report {filename} not found")

    file_bytes = file_path.read_bytes()
    raw_text, _ = extract_text_from_file(file_bytes, filename)
    return extract_biomarkers_with_llm(raw_text, allow_cloud_llm=allow_cloud_llm)


POPULATION_CAVEAT_NOTE = (
    "Clinical & Population Limitation Note: The PhenoAge biological age algorithm was developed "
    "and validated on the US population (NHANES III and IV cohorts). Reference ranges have been "
    "adapted for Indian clinical standards, but biological age calculations for Indian users should "
    "be interpreted as informational estimates and not definitive clinical or diagnostic measurements. "
    "Always discuss comprehensive health assessments with a qualified medical professional."
)


@app.post("/api/analyze", response_model=AnalysisResponse)
def analyze_biomarkers(req: AnalysisRequest) -> AnalysisResponse:
    """
    Accepts confirmed biomarker values and chronological age, performs unit normalization,
    computes Levine (2018) PhenoAge, and assesses multi-organ preventive risk flags.
    """
    normalized_list = []
    pheno_inputs: Dict[str, Any] = {}
    risk_inputs: Dict[str, Any] = {}

    for b in req.biomarkers:
        if b.value is not None:
            norm_val, norm_unit, ref_range = normalize_biomarker(
                b.standard_id.value,
                b.value,
                b.unit,
                sex=req.patient_gender
            )
            norm_item = BiomarkerItem(
                standard_id=b.standard_id,
                display_name=b.display_name,
                raw_name=b.raw_name,
                value=norm_val,
                unit=norm_unit,
                standard_unit=norm_unit,
                reference_range=ref_range,
                confidence=b.confidence,
                flag=b.flag,
                needs_review=b.needs_review,
                source_text=b.source_text,
                bounding_box=b.bounding_box,
            )
            normalized_list.append(norm_item)
            # PhenoAge must never be computed from unconfirmed / needs_review values.
            if not b.needs_review and b.confidence >= 0.8:
                pheno_inputs[b.standard_id.value] = norm_val
            risk_inputs[b.standard_id.value] = b.value
            if b.standard_id.value == "glucose_fasting":
                risk_inputs["glucose"] = b.value

    pheno_res_dict = calculate_phenoage(pheno_inputs, req.chronological_age)
    pheno_result = PhenoAgeResult(**pheno_res_dict)
    flags_list = evaluate_risk_flags(risk_inputs, sex=req.patient_gender)
    risk_flags = [RiskFlagItem(**f) for f in flags_list]
    next_steps = compute_next_steps(req.biomarkers, {"gender": req.patient_gender})

    return AnalysisResponse(
        chronological_age=req.chronological_age,
        patient_gender=req.patient_gender,
        phenoage=pheno_result,
        risk_flags=risk_flags,
        normalized_biomarkers=normalized_list,
        population_caveat=POPULATION_CAVEAT_NOTE,
        next_steps=next_steps,
        emergency_safety_text=get_emergency_safety_text(),
    )


@app.post("/api/next-steps", response_model=NextStepsResponse)
def evaluate_next_steps(req: NextStepsRequest) -> NextStepsResponse:
    """Deterministically evaluate tiered follow-up steps from confirmed biomarkers."""
    patient_ctx = req.patient_info if req.patient_info is not None else {"gender": req.patient_gender}
    if req.patient_info is not None and not req.patient_info.gender and req.patient_gender:
        patient_ctx = {"gender": req.patient_gender}
    steps = compute_next_steps(req.biomarkers, patient_ctx)
    return NextStepsResponse(
        next_steps=steps,
        emergency_safety_text=get_emergency_safety_text(),
    )


@app.post("/api/explain", response_model=ExplanationResponse)
def explain_biomarkers(req: ExplanationRequest) -> ExplanationResponse:
    """Generate bilingual plain-language explanations and doctor questions."""
    return generate_bilingual_explanation(req)


@app.post("/api/chat", response_model=ChatResponse)
def chat_with_healthspan_companion(req: ChatRequest) -> ChatResponse:
    """Answer an educational question using only the confirmed report context supplied."""
    try:
        return answer_health_question(req)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/api/export/pdf")
def export_clinician_pdf(req: ClinicalExportRequest):
    """Generate a single-page clinician handoff PDF."""
    pdf_bytes = generate_clinician_pdf(req)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=Healthspan_Passport_Clinical_Summary.pdf"}
    )


@app.post("/api/export/fhir")
def export_fhir_bundle(req: ClinicalExportRequest) -> Dict[str, Any]:
    """Generate an HL7 FHIR R4 Bundle with LOINC observation codes."""
    return generate_fhir_bundle(req)
