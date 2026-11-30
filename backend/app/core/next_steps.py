"""
Deterministic clinical next-steps engine.

Strictly loads rule thresholds and metadata from next_steps_rules.json, applies
unit normalization to confirmed (non-needs_review, confidence >= 0.8) biomarkers
only, evaluates missing Levine PhenoAge markers, and orders output by clinical
urgency tier. Never invokes an LLM and never renders diagnostic claims.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.normalizer import clean_unit_str
from app.core.phenoage import PHENOAGE_REQUIRED_KEYS
from app.schemas.biomarker import BiomarkerItem, NextStepItem

_RULES_PATH = Path(__file__).resolve().parent / "next_steps_rules.json"

TIER_PRIORITY: Dict[str, int] = {
    "Seek prompt medical advice": 0,
    "Discuss with a doctor soon": 1,
    "Routine follow-up": 2,
}

PHENOAGE_DISPLAY_NAMES: Dict[str, str] = {
    "albumin": "Serum Albumin",
    "creatinine": "Serum Creatinine",
    "glucose": "Fasting Blood Glucose",
    "glucose_fasting": "Fasting Blood Glucose",
    "crp": "hs-CRP (C-Reactive Protein)",
    "lymphocyte_pct": "Lymphocytes (%)",
    "mcv": "Mean Corpuscular Volume (MCV)",
    "rdw": "Red Cell Distribution Width (RDW)",
    "alp": "Alkaline Phosphatase (ALP)",
    "wbc": "Total WBC / Leukocyte Count",
}

PHENOAGE_SOURCE_NAME = "Levine ME et al., Aging (2018) - PhenoAge 9-Biomarker Panel"
PHENOAGE_SOURCE_URL = "https://pmc.ncbi.nlm.nih.gov/articles/PMC5940111/"

_RULES_CACHE: Optional[Dict[str, Any]] = None


def load_rules_config() -> Dict[str, Any]:
    """Load deterministic Next Steps rules JSON from disk."""
    global _RULES_CACHE
    if _RULES_CACHE is None:
        _RULES_CACHE = json.loads(_RULES_PATH.read_text(encoding="utf-8"))
    return _RULES_CACHE


def get_emergency_safety_text() -> str:
    """Return standard emergency red-flag safety notice from the rules file."""
    return str(load_rules_config().get("emergency_safety_text", ""))


def _is_confirmed_biomarker(item: BiomarkerItem) -> bool:
    """Return True only if value is numeric, high-confidence, and user-confirmed."""
    return (
        item.value is not None
        and not item.needs_review
        and float(item.confidence) >= 0.8
    )


def convert_to_rule_unit(
    standard_id: str,
    value: float,
    unit: str,
    target_unit: str,
) -> Optional[float]:
    """
    Convert a confirmed biomarker value into the target unit expected by a rule.
    Returns None if the supplied unit is unrecognized for that biomarker.
    """
    clean_in = clean_unit_str(unit)
    clean_target = clean_unit_str(target_unit)

    if not clean_in or clean_in == clean_target:
        return float(value)

    if standard_id == "glucose_fasting" and clean_target == "mg/dl":
        if "mmol/l" in clean_in:
            return float(value) * 18.0182
        if "mg/dl" in clean_in:
            return float(value)
        return None

    if standard_id == "hba1c" and clean_target == "%":
        if "%" in clean_in or "ngsp" in clean_in:
            return float(value)
        if "mmol/mol" in clean_in:
            return (float(value) / 10.929) + 2.15
        return None

    if standard_id in {"cholesterol_total", "cholesterol_ldl", "cholesterol_hdl"} and clean_target == "mg/dl":
        if "mmol/l" in clean_in:
            return float(value) * 38.67
        if "mg/dl" in clean_in:
            return float(value)
        return None

    if standard_id == "triglycerides" and clean_target == "mg/dl":
        if "mmol/l" in clean_in:
            return float(value) * 88.57
        if "mg/dl" in clean_in:
            return float(value)
        return None

    if standard_id == "creatinine" and clean_target == "mg/dl":
        if "umol/l" in clean_in or "µmol/l" in clean_in:
            return float(value) / 88.4
        if "mg/dl" in clean_in:
            return float(value)
        return None

    if standard_id == "bilirubin_total" and clean_target == "mg/dl":
        if "umol/l" in clean_in or "µmol/l" in clean_in:
            return float(value) / 17.104
        if "mg/dl" in clean_in:
            return float(value)
        return None

    if standard_id == "hemoglobin" and clean_target == "g/dl":
        if "g/dl" in clean_in or "gm/dl" in clean_in or "g%" in clean_in:
            return float(value)
        if clean_in in {"g/l", "gm/l"}:
            return float(value) / 10.0
        return None

    if standard_id == "crp" and clean_target == "mg/l":
        if "mg/dl" in clean_in:
            return float(value) * 10.0
        if "mg/l" in clean_in:
            return float(value)
        return None

    if standard_id in {"wbc", "platelets"} and clean_target == "10^3/ul":
        if clean_in in {"10^3/ul", "10^9/l", "x10^9/l", "k/ul", "k/cumm", "10*3/ul", "10^3/cumm", "thou/cumm", "thou/ul"}:
            return float(value)
        if "lakhs" in clean_in or "lakh" in clean_in or "10^5" in clean_in:
            return float(value) * 100.0
        if "cells/cumm" in clean_in or "/cumm" in clean_in or "/ul" in clean_in or "/mm3" in clean_in:
            return float(value) / 1000.0 if float(value) > 100.0 else float(value)
        return None

    if standard_id in {"alt_sgpt", "ast_sgot"} and clean_target == "u/l":
        if clean_in in {"u/l", "iu/l"}:
            return float(value)
        return None

    if standard_id == "egfr" and clean_target == "ml/min/1.73m2":
        if "ml/min" in clean_in:
            return float(value)
        return None

    return None


def _normalize_sex(patient_info: Any) -> str:
    """Resolve normalized patient sex ('male', 'female', or 'default')."""
    raw_sex = None
    if isinstance(patient_info, dict):
        raw_sex = patient_info.get("gender") or patient_info.get("patient_gender")
    elif patient_info is not None:
        raw_sex = getattr(patient_info, "gender", None) or getattr(patient_info, "patient_gender", None)

    s = str(raw_sex or "").strip().lower()
    if s.startswith("m"):
        return "male"
    if s.startswith("f"):
        return "female"
    return "default"


def _matches_bounds(val: float, bounds: Dict[str, Any]) -> bool:
    """Evaluate min/max inclusive/exclusive bounds against numeric value."""
    has_bound = False
    if "min" in bounds and bounds["min"] is not None:
        has_bound = True
        min_v = float(bounds["min"])
        if bounds.get("min_inclusive", True):
            if val < min_v:
                return False
        else:
            if val <= min_v:
                return False

    if "max" in bounds and bounds["max"] is not None:
        has_bound = True
        max_v = float(bounds["max"])
        if bounds.get("max_inclusive", True):
            if val > max_v:
                return False
        else:
            if val >= max_v:
                return False

    return has_bound


def _evaluate_rule(
    rule: Dict[str, Any],
    confirmed_map: Dict[str, BiomarkerItem],
    sex_key: str,
) -> Optional[NextStepItem]:
    """Evaluate a single declarative JSON rule against confirmed biomarkers."""
    condition = rule["condition"]
    target_unit = condition["unit"]
    bounds = condition.get("sex_specific", {}).get(sex_key) if "sex_specific" in condition else condition
    if not bounds:
        bounds = condition.get("sex_specific", {}).get("default", {})

    matched_values: List[Tuple[str, float]] = []
    for biomarker_key in rule["biomarkers"]:
        item = confirmed_map.get(biomarker_key)
        if item is None or item.value is None:
            continue
        converted = convert_to_rule_unit(biomarker_key, float(item.value), item.unit, target_unit)
        if converted is None:
            continue
        if _matches_bounds(converted, bounds):
            matched_values.append((biomarker_key, round(converted, 2)))

    if not matched_values:
        return None

    primary_key, display_val = matched_values[0]
    val_str = f"{display_val:g}"
    why_text = rule["why_template"].format(
        value=val_str,
        unit=target_unit,
        biomarker=primary_key,
    )
    questions = [
        q.format(value=val_str, unit=target_unit, biomarker=primary_key)
        for q in rule["questions_for_doctor"]
    ]

    return NextStepItem(
        rule_id=rule["id"],
        tier=rule["tier"],
        title=rule["title"],
        biomarkers=list(rule["biomarkers"]),
        observed_value=f"{val_str} {target_unit}",
        why=why_text,
        specialist_type=rule["specialist_type"],
        questions_for_doctor=questions,
        retest_window=rule["retest_window"],
        source_name=rule["source_name"],
        source_url=rule["source_url"],
    )


def _build_missing_phenoage_step(confirmed_keys: set[str]) -> Optional[NextStepItem]:
    """Emit a navigation step if any of the 9 PhenoAge markers are missing/unconfirmed."""
    missing_keys = [
        ("glucose_fasting" if k == "glucose" else k)
        for k in PHENOAGE_REQUIRED_KEYS
        if k not in confirmed_keys
    ]
    if not missing_keys:
        return None

    missing_labels = [PHENOAGE_DISPLAY_NAMES.get(k, k) for k in missing_keys]
    missing_str = ", ".join(missing_labels)

    return NextStepItem(
        rule_id="phenoage_missing_markers",
        tier="Routine follow-up",
        title="Missing markers needed to compute biological age (PhenoAge)",
        biomarkers=missing_keys,
        observed_value=f"{len(missing_keys)} of 9 missing",
        why=(
            f"Levine PhenoAge biological age cannot be computed without these confirmed marker(s): "
            f"{missing_str}. Ask your doctor or pathology lab to include them on your next panel."
        ),
        specialist_type="Primary Care / Preventive Medicine Physician (standard pathology lab)",
        questions_for_doctor=[
            f"Can we add {missing_str} to my next blood test order?",
            "Do any of these missing tests require an overnight fast before sample collection?",
            "Given my current routine panel, would adding these markers change my preventive plan?",
        ],
        retest_window="Ask your doctor when scheduling your next checkup (commonly 3-6 months)",
        source_name=PHENOAGE_SOURCE_NAME,
        source_url=PHENOAGE_SOURCE_URL,
    )


def compute_next_steps(
    biomarkers: List[BiomarkerItem],
    patient_info: Any = None,
) -> List[NextStepItem]:
    """
    Deterministically evaluate clinical follow-up steps from CONFIRMED biomarkers only.
    Returns steps sorted strictly from highest clinical urgency tier to lowest.
    """
    config = load_rules_config()
    sex_key = _normalize_sex(patient_info)

    confirmed_map: Dict[str, BiomarkerItem] = {}
    for item in biomarkers:
        if not _is_confirmed_biomarker(item):
            continue
        std_key = item.standard_id.value if hasattr(item.standard_id, "value") else str(item.standard_id)
        confirmed_map[std_key] = item
        if std_key == "glucose_fasting":
            confirmed_map["glucose"] = item
        elif std_key == "glucose":
            confirmed_map.setdefault("glucose_fasting", item)

    steps: List[NextStepItem] = []
    for idx, rule in enumerate(config.get("rules", [])):
        evaluated = _evaluate_rule(rule, confirmed_map, sex_key)
        if evaluated is not None:
            steps.append(evaluated)

    missing_step = _build_missing_phenoage_step(set(confirmed_map.keys()))
    if missing_step is not None:
        steps.append(missing_step)

    steps.sort(key=lambda s: TIER_PRIORITY.get(s.tier, 99))
    return steps
