import json
from pathlib import Path
from typing import Any, List, Optional

import pytest
from fastapi.testclient import TestClient

from app.core.next_steps import (
    TIER_PRIORITY,
    compute_next_steps,
    load_rules_config,
)
from app.main import app
from app.schemas.biomarker import BiomarkerFlag, BiomarkerItem, CanonicalBiomarker, PatientInfo

ROOT_DIR = Path(__file__).resolve().parents[2]
GROUND_TRUTH_PATH = ROOT_DIR / "data" / "ground_truth.json"

ALL_PHENOAGE_CONFIRMED: List[tuple[CanonicalBiomarker, float, str]] = [
    (CanonicalBiomarker.ALBUMIN, 4.5, "g/dL"),
    (CanonicalBiomarker.CREATININE, 0.9, "mg/dL"),
    (CanonicalBiomarker.GLUCOSE_FASTING, 88.0, "mg/dL"),
    (CanonicalBiomarker.CRP, 0.8, "mg/L"),
    (CanonicalBiomarker.LYMPHOCYTE_PCT, 32.0, "%"),
    (CanonicalBiomarker.MCV, 89.0, "fL"),
    (CanonicalBiomarker.RDW, 12.8, "%"),
    (CanonicalBiomarker.ALP, 78.0, "U/L"),
    (CanonicalBiomarker.WBC, 6.8, "10^3/uL"),
]


def _make_item(
    std_id: CanonicalBiomarker,
    value: Optional[float],
    unit: str,
    *,
    needs_review: bool = False,
    confidence: float = 0.99,
) -> BiomarkerItem:
    return BiomarkerItem(
        standard_id=std_id,
        display_name=std_id.value,
        raw_name=std_id.value,
        value=value,
        unit=unit,
        standard_unit=unit,
        confidence=confidence,
        needs_review=needs_review,
        flag=BiomarkerFlag.NORMAL,
    )


def _panel_with_override(
    std_id: CanonicalBiomarker,
    value: float,
    unit: str,
    *,
    sex: str = "male",
    needs_review: bool = False,
    confidence: float = 0.99,
) -> List[str]:
    """Run compute_next_steps with healthy PhenoAge baseline + one overridden marker."""
    items_by_id = {
        k: _make_item(k, v, u) for k, v, u in ALL_PHENOAGE_CONFIRMED
    }
    items_by_id[std_id] = _make_item(
        std_id, value, unit, needs_review=needs_review, confidence=confidence
    )
    steps = compute_next_steps(list(items_by_id.values()), PatientInfo(gender=sex))
    return [s.rule_id for s in steps]


def test_rules_json_schema_and_framing():
    config = load_rules_config()
    rules = config["rules"]
    assert len(rules) >= 20
    allowed_tiers = set(TIER_PRIORITY.keys())
    for rule in rules:
        assert rule["id"]
        assert isinstance(rule["biomarkers"], list) and len(rule["biomarkers"]) >= 1
        assert "unit" in rule["condition"]
        assert rule["tier"] in allowed_tiers
        assert "{value}" in rule["why_template"] or rule["why_template"]
        assert "you have " not in rule["why_template"].lower()
        assert rule["specialist_type"]
        assert 2 <= len(rule["questions_for_doctor"]) <= 4
        assert rule["retest_window"]
        assert rule["source_name"]
        assert rule["source_url"].startswith("https://")


@pytest.mark.parametrize(
    "biomarker,unit,sex,value,expected_rule",
    [
        # Glucose boundaries: <100 normal, 100-125.9 prediabetes, 126-250 diabetes, >250 severe
        (CanonicalBiomarker.GLUCOSE_FASTING, "mg/dL", "male", 99.9, None),
        (CanonicalBiomarker.GLUCOSE_FASTING, "mg/dL", "male", 100.0, "glucose_prediabetes_range"),
        (CanonicalBiomarker.GLUCOSE_FASTING, "mg/dL", "male", 125.9, "glucose_prediabetes_range"),
        (CanonicalBiomarker.GLUCOSE_FASTING, "mg/dL", "male", 126.0, "glucose_diabetes_range"),
        (CanonicalBiomarker.GLUCOSE_FASTING, "mg/dL", "male", 250.0, "glucose_diabetes_range"),
        (CanonicalBiomarker.GLUCOSE_FASTING, "mg/dL", "male", 250.1, "glucose_severe_hyperglycemia"),
        # HbA1c boundaries: <5.7 normal, 5.7-6.49 prediabetes, >=6.5 diabetes
        (CanonicalBiomarker.HBA1C, "%", "female", 5.6, None),
        (CanonicalBiomarker.HBA1C, "%", "female", 5.7, "hba1c_prediabetes_range"),
        (CanonicalBiomarker.HBA1C, "%", "female", 6.4, "hba1c_prediabetes_range"),
        (CanonicalBiomarker.HBA1C, "%", "female", 6.5, "hba1c_diabetes_range"),
        # Triglycerides: <150 normal, 150-199.9 borderline, 200-499.9 high, >=500 pancreatitis risk
        (CanonicalBiomarker.TRIGLYCERIDES, "mg/dL", "male", 149.9, None),
        (CanonicalBiomarker.TRIGLYCERIDES, "mg/dL", "male", 150.0, "triglycerides_borderline_high"),
        (CanonicalBiomarker.TRIGLYCERIDES, "mg/dL", "male", 199.9, "triglycerides_borderline_high"),
        (CanonicalBiomarker.TRIGLYCERIDES, "mg/dL", "male", 200.0, "triglycerides_high"),
        (CanonicalBiomarker.TRIGLYCERIDES, "mg/dL", "male", 499.9, "triglycerides_high"),
        (CanonicalBiomarker.TRIGLYCERIDES, "mg/dL", "male", 500.0, "triglycerides_severe_pancreatitis_risk"),
        # LDL: <130 normal, 130-159.9 borderline, 160-189.9 high, >=190 very high
        (CanonicalBiomarker.CHOLESTEROL_LDL, "mg/dL", "male", 129.9, None),
        (CanonicalBiomarker.CHOLESTEROL_LDL, "mg/dL", "male", 130.0, "ldl_borderline_high"),
        (CanonicalBiomarker.CHOLESTEROL_LDL, "mg/dL", "male", 159.9, "ldl_borderline_high"),
        (CanonicalBiomarker.CHOLESTEROL_LDL, "mg/dL", "male", 160.0, "ldl_high"),
        (CanonicalBiomarker.CHOLESTEROL_LDL, "mg/dL", "male", 189.9, "ldl_high"),
        (CanonicalBiomarker.CHOLESTEROL_LDL, "mg/dL", "male", 190.0, "ldl_very_high"),
        # Total Cholesterol: <200 normal, 200-239.9 borderline, >=240 high
        (CanonicalBiomarker.CHOLESTEROL_TOTAL, "mg/dL", "male", 199.9, None),
        (CanonicalBiomarker.CHOLESTEROL_TOTAL, "mg/dL", "male", 200.0, "total_cholesterol_borderline"),
        (CanonicalBiomarker.CHOLESTEROL_TOTAL, "mg/dL", "male", 239.9, "total_cholesterol_borderline"),
        (CanonicalBiomarker.CHOLESTEROL_TOTAL, "mg/dL", "male", 240.0, "total_cholesterol_high"),
        # Hemoglobin sex-specific + moderate + severe
        (CanonicalBiomarker.HEMOGLOBIN, "g/dL", "male", 13.0, None),
        (CanonicalBiomarker.HEMOGLOBIN, "g/dL", "male", 12.9, "hemoglobin_mild_anaemia"),
        (CanonicalBiomarker.HEMOGLOBIN, "g/dL", "female", 12.0, None),
        (CanonicalBiomarker.HEMOGLOBIN, "g/dL", "female", 11.9, "hemoglobin_mild_anaemia"),
        (CanonicalBiomarker.HEMOGLOBIN, "g/dL", "female", 10.9, "hemoglobin_moderate_anaemia"),
        (CanonicalBiomarker.HEMOGLOBIN, "g/dL", "female", 8.0, "hemoglobin_moderate_anaemia"),
        (CanonicalBiomarker.HEMOGLOBIN, "g/dL", "female", 7.9, "hemoglobin_severe_anaemia"),
        # Platelets: <50 severe, 50-149.9 low, >=150 normal
        (CanonicalBiomarker.PLATELETS, "10^3/uL", "male", 150.0, None),
        (CanonicalBiomarker.PLATELETS, "10^3/uL", "male", 149.9, "platelets_low"),
        (CanonicalBiomarker.PLATELETS, "10^3/uL", "male", 50.0, "platelets_low"),
        (CanonicalBiomarker.PLATELETS, "10^3/uL", "male", 49.9, "platelets_severe_thrombocytopenia"),
        # WBC: <4.5 low, 4.5-11.0 normal, >11.0 high
        (CanonicalBiomarker.WBC, "10^3/uL", "male", 4.4, "wbc_low_out_of_range"),
        (CanonicalBiomarker.WBC, "10^3/uL", "male", 4.5, None),
        (CanonicalBiomarker.WBC, "10^3/uL", "male", 11.0, None),
        (CanonicalBiomarker.WBC, "10^3/uL", "male", 11.1, "wbc_high_out_of_range"),
        # eGFR: >=60 normal, 30-59.9 G3, <30 G4/G5
        (CanonicalBiomarker.EGFR, "mL/min/1.73m2", "male", 60.0, None),
        (CanonicalBiomarker.EGFR, "mL/min/1.73m2", "male", 59.9, "egfr_moderate_g3"),
        (CanonicalBiomarker.EGFR, "mL/min/1.73m2", "male", 30.0, "egfr_moderate_g3"),
        (CanonicalBiomarker.EGFR, "mL/min/1.73m2", "male", 29.9, "egfr_severe_g4_g5"),
        # hs-CRP: <=3.0 normal/avg, 3.01-10.0 high risk, >10.0 acute repeat
        (CanonicalBiomarker.CRP, "mg/L", "male", 3.0, None),
        (CanonicalBiomarker.CRP, "mg/L", "male", 3.1, "crp_elevated_cv_risk"),
        (CanonicalBiomarker.CRP, "mg/L", "male", 10.0, "crp_elevated_cv_risk"),
        (CanonicalBiomarker.CRP, "mg/L", "male", 10.1, "crp_acute_repeat"),
    ],
)
def test_threshold_boundaries(biomarker, unit, sex, value, expected_rule):
    fired = _panel_with_override(biomarker, value, unit, sex=sex)
    if expected_rule is None:
        assert fired == []
    else:
        assert fired == [expected_rule]


def test_sex_specific_thresholds():
    # HDL: 45 mg/dL is low for female (<50) but fine for male (<40)
    assert _panel_with_override(CanonicalBiomarker.CHOLESTEROL_HDL, 45.0, "mg/dL", sex="female") == ["hdl_low_sex_specific"]
    assert _panel_with_override(CanonicalBiomarker.CHOLESTEROL_HDL, 45.0, "mg/dL", sex="male") == []

    # Creatinine: 1.2 mg/dL is above female ref (>1.1) but within male ref (<=1.3)
    assert _panel_with_override(CanonicalBiomarker.CREATININE, 1.2, "mg/dL", sex="female") == ["creatinine_above_reference"]
    assert _panel_with_override(CanonicalBiomarker.CREATININE, 1.2, "mg/dL", sex="male") == []

    # ALT: 28 U/L is borderline for female (>25) but normal for male (<=33); 55 is >=2x ULN for female
    assert _panel_with_override(CanonicalBiomarker.ALT_SGPT, 28.0, "U/L", sex="female") == ["alt_borderline_elevation"]
    assert _panel_with_override(CanonicalBiomarker.ALT_SGPT, 28.0, "U/L", sex="male") == []
    assert _panel_with_override(CanonicalBiomarker.ALT_SGPT, 55.0, "U/L", sex="female") == ["alt_moderate_elevation"]
    assert _panel_with_override(CanonicalBiomarker.ALT_SGPT, 55.0, "U/L", sex="male") == ["alt_borderline_elevation"]
    assert _panel_with_override(CanonicalBiomarker.ALT_SGPT, 400.0, "U/L", sex="female") == ["alt_severe_acute"]
    assert _panel_with_override(CanonicalBiomarker.ALT_SGPT, 400.0, "U/L", sex="male") == ["alt_moderate_elevation"]


def test_unit_conversions_and_unknown_unit_fail_closed():
    assert _panel_with_override(CanonicalBiomarker.GLUCOSE_FASTING, 7.0, "mmol/L") == ["glucose_diabetes_range"]
    assert _panel_with_override(CanonicalBiomarker.CRP, 0.52, "mg/dL") == ["crp_elevated_cv_risk"]
    assert _panel_with_override(CanonicalBiomarker.CRP, 1.2, "mg/dL") == ["crp_acute_repeat"]
    assert _panel_with_override(CanonicalBiomarker.CREATININE, 168.0, "µmol/L", sex="male") == ["creatinine_above_reference"]
    assert _panel_with_override(CanonicalBiomarker.HEMOGLOBIN, 75.0, "g/L", sex="male") == ["hemoglobin_severe_anaemia"]
    assert _panel_with_override(CanonicalBiomarker.PLATELETS, 45000.0, "cells/cumm") == ["platelets_severe_thrombocytopenia"]
    assert _panel_with_override(CanonicalBiomarker.CHOLESTEROL_LDL, 5.0, "mmol/L") == ["ldl_very_high"]
    assert _panel_with_override(CanonicalBiomarker.TRIGLYCERIDES, 6.0, "mmol/L") == ["triglycerides_severe_pancreatitis_risk"]
    assert _panel_with_override(CanonicalBiomarker.BILIRUBIN_TOTAL, 25.0, "umol/L") == ["bilirubin_total_elevated"]
    # Unrecognized unit should never guess/fire
    assert _panel_with_override(CanonicalBiomarker.CHOLESTEROL_LDL, 999.0, "arbitrary_units") == []


def test_unconfirmed_or_low_confidence_never_fires():
    # Glucose = 300 with needs_review=True -> must NOT trigger glucose rule, AND glucose is treated missing for PhenoAge
    items_by_id = {k: _make_item(k, v, u) for k, v, u in ALL_PHENOAGE_CONFIRMED}
    items_by_id[CanonicalBiomarker.GLUCOSE_FASTING] = _make_item(
        CanonicalBiomarker.GLUCOSE_FASTING, 300.0, "mg/dL", needs_review=True, confidence=0.95
    )
    steps_review = compute_next_steps(list(items_by_id.values()), PatientInfo(gender="male"))
    assert [s.rule_id for s in steps_review] == ["phenoage_missing_markers"]
    assert "glucose_fasting" in steps_review[0].biomarkers

    # Confidence 0.79 (< 0.8) -> must NOT trigger severe anemia or elevated TG
    items_by_id[CanonicalBiomarker.GLUCOSE_FASTING] = _make_item(
        CanonicalBiomarker.GLUCOSE_FASTING, 88.0, "mg/dL"
    )
    items_by_id[CanonicalBiomarker.HEMOGLOBIN] = _make_item(
        CanonicalBiomarker.HEMOGLOBIN, 6.0, "g/dL", needs_review=False, confidence=0.79
    )
    steps_low_conf = compute_next_steps(list(items_by_id.values()), PatientInfo(gender="female"))
    assert steps_low_conf == []


def test_missing_phenoage_markers_emits_step():
    # Remove hs-CRP only -> emits missing-test guidance specifically naming hs-CRP
    partial = [_make_item(k, v, u) for k, v, u in ALL_PHENOAGE_CONFIRMED if k != CanonicalBiomarker.CRP]
    steps = compute_next_steps(partial, PatientInfo(gender="female"))
    assert len(steps) == 1
    assert steps[0].rule_id == "phenoage_missing_markers"
    assert steps[0].biomarkers == ["crp"]
    assert "hs-CRP" in steps[0].why
    assert "cannot be computed" in steps[0].why


def test_sorting_by_tier_priority():
    items = [_make_item(k, v, u) for k, v, u in ALL_PHENOAGE_CONFIRMED]
    items.append(_make_item(CanonicalBiomarker.CHOLESTEROL_LDL, 140.0, "mg/dL"))  # Routine follow-up
    items.append(_make_item(CanonicalBiomarker.HBA1C, 6.9, "%"))  # Discuss with a doctor soon
    items.append(_make_item(CanonicalBiomarker.TRIGLYCERIDES, 550.0, "mg/dL"))  # Seek prompt medical advice

    steps = compute_next_steps(items, PatientInfo(gender="male"))
    tiers = [s.tier for s in steps]
    assert tiers == [
        "Seek prompt medical advice",
        "Discuss with a doctor soon",
        "Routine follow-up",
    ]


def test_golden_all_15_ground_truth_reports():
    gt = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    expected_rules_by_file = {
        "01_dr_lal_healthy_adult.pdf": set(),
        "02_metropolis_prediabetic.pdf": {
            "glucose_prediabetes_range",
            "hba1c_prediabetes_range",
            "triglycerides_borderline_high",
            "total_cholesterol_borderline",
        },
        "03_apollo_anemia_female.pdf": {"hemoglobin_moderate_anaemia"},
        "04_srl_renal_risk.pdf": {"creatinine_above_reference", "crp_elevated_cv_risk"},
        "05_max_liver_inflammation.pdf": {
            "glucose_prediabetes_range",
            "alt_moderate_elevation",
            "ast_moderate_elevation",
            "bilirubin_total_elevated",
            "crp_elevated_cv_risk",
        },
        "06_quest_missing_crp.pdf": {"phenoage_missing_markers"},
        "07_suburban_geriatric.pdf": {
            "glucose_prediabetes_range",
            "creatinine_above_reference",
            "crp_elevated_cv_risk",
        },
        "08_medall_young_athlete.pdf": set(),
        "09_phone_photo_cbc_skewed.jpg": {"phenoage_missing_markers"},
        "10_phone_photo_metabolic_shadow.jpg": {
            "glucose_diabetes_range",
            "phenoage_missing_markers",
        },
        "11_phone_photo_lipid_creased.jpg": {
            "triglycerides_borderline_high",
            "ldl_borderline_high",
            "total_cholesterol_borderline",
            "hdl_low_sex_specific",
            "phenoage_missing_markers",
        },
        "12_phone_photo_liver_angle.jpg": {
            "alt_moderate_elevation",
            "ast_borderline_elevation",
            "bilirubin_total_elevated",
            "phenoage_missing_markers",
        },
        "13_phone_photo_diabetes_panel.jpg": {
            "glucose_diabetes_range",
            "hba1c_diabetes_range",
            "phenoage_missing_markers",
        },
        "14_phone_photo_routine_health_check.jpg": {"phenoage_missing_markers"},
        "15_phone_photo_low_contrast.jpg": {"phenoage_missing_markers"},
    }

    assert set(gt.keys()) == set(expected_rules_by_file.keys())
    for fname, rec in gt.items():
        items = [
            _make_item(CanonicalBiomarker(k), float(v["value"]), v["unit"])
            for k, v in rec["biomarkers"].items()
        ]
        patient = PatientInfo(
            name=rec["patient"].get("name"),
            age=rec["patient"].get("age"),
            gender=rec["patient"].get("gender"),
        )
        steps = compute_next_steps(items, patient)
        actual_ids = {s.rule_id for s in steps}
        assert actual_ids == expected_rules_by_file[fname], f"Mismatch for {fname}: {actual_ids}"

        if fname == "01_dr_lal_healthy_adult.pdf":
            assert steps == []


def test_api_next_steps_and_analyze_integration():
    client = TestClient(app)
    payload_items = [
        {
            "standard_id": "glucose_fasting",
            "display_name": "Fasting Glucose",
            "raw_name": "Fasting Glucose",
            "value": 132.0,
            "unit": "mg/dL",
            "standard_unit": "mg/dL",
            "confidence": 0.99,
            "needs_review": False,
        },
        {
            "standard_id": "crp",
            "display_name": "hs-CRP",
            "raw_name": "hs-CRP",
            "value": 4.2,
            "unit": "mg/L",
            "standard_unit": "mg/L",
            "confidence": 0.95,
            "needs_review": False,
        },
    ]

    res = client.post(
        "/api/next-steps",
        json={"biomarkers": payload_items, "patient_gender": "female"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "emergency_safety_text" in body and "chest pain" in body["emergency_safety_text"].lower()
    ids = {s["rule_id"] for s in body["next_steps"]}
    assert ids == {"glucose_diabetes_range", "crp_elevated_cv_risk", "phenoage_missing_markers"}

    analyze_res = client.post(
        "/api/analyze",
        json={
            "chronological_age": 42,
            "patient_gender": "female",
            "biomarkers": payload_items,
        },
    )
    assert analyze_res.status_code == 200
    analyze_body = analyze_res.json()
    assert {s["rule_id"] for s in analyze_body["next_steps"]} == ids
    assert analyze_body["emergency_safety_text"]
