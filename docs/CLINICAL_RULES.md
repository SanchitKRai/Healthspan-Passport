# Clinical Next Steps Rules & Source Verification

> **Prototype Disclaimer — Not Clinically Reviewed, Not a Medical Device:**
> Healthspan Passport's Next Steps engine is a software **prototype for screening and care-navigation support only**. It has **not** been clinically reviewed or validated by licensed physicians, is **not** a medical device or Software as a Medical Device (SaMD), and never renders a medical diagnosis or treatment plan (it never tells a user *"you have X"*). All outputs fire deterministically from static rules stored in [`backend/app/core/next_steps_rules.json`](../backend/app/core/next_steps_rules.json) — no LLM is involved in the clinical rules pipeline — and rules fire **only** on user-confirmed biomarker values (`needs_review = false` and `confidence >= 0.8`).

---

## Architecture & Safety Guarantees

1. **Declarative Rule Data (`backend/app/core/next_steps_rules.json`):** Every clinical rule lives outside Python logic in structured JSON with `id`, `biomarkers`, `condition`, `tier`, `title`, `why_template`, `specialist_type`, `questions_for_doctor`, `retest_window`, `source_name`, and verified `source_url`.
2. **Confirmed-Value Gating (`backend/app/core/next_steps.py`):** `compute_next_steps(biomarkers, patient_info)` ignores any biomarker whose value is `None`, `needs_review=True`, or `confidence < 0.8`. Unrecognized units fail closed and never trigger a rule.
3. **Three Urgency Tiers (Text + Icon in UI, Sorted Highest First):**
   - `Seek prompt medical advice` (`🚨`) — reserved exclusively for criteria backed by an explicit urgent/severe authority threshold (severe hyperglycemia >250 mg/dL, triglycerides ≥500 mg/dL acute pancreatitis risk, severe anaemia hemoglobin <8.0 g/dL, severe thrombocytopenia platelets <50×10³/µL, eGFR <30 mL/min/1.73m² nephrology referral, and ALT >15× ACG ULN).
   - `Discuss with a doctor soon` (`⚠️`)
   - `Routine follow-up` (`📋`)
4. **Emergency Red-Flag Notice:** Displayed persistently alongside follow-up steps advising immediate emergency care for chest pain, severe breathlessness, sudden confusion, fainting, persistent vomiting, or active heavy bleeding.
5. **Missing PhenoAge Markers:** Whenever any of the 9 Levine (2018) PhenoAge biomarkers is missing or unconfirmed, a deterministic `"Routine follow-up"` step lists the exact missing marker(s), explains biological age cannot be computed without them, and suggests what to ask a doctor or pathology lab to add.

---

## Active Deterministic Rules Table

| Rule ID | Biomarker(s) | Verified Threshold Condition | Urgency Tier | Suggested Specialist | Retest Window | Primary Source |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `glucose_severe_hyperglycemia` | `glucose_fasting` | `> 250 mg/dL` | Seek prompt medical advice | Physician / Urgent Care or Endocrinologist | Prompt confirmation; 1–3 mos once stable | [ADA/EASD Hyperglycemic Crises Consensus (2024)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11272983/) |
| `glucose_diabetes_range` | `glucose_fasting` | `126–250 mg/dL` | Discuss with a doctor soon | Primary Care Physician or Endocrinologist | Confirm promptly; ~3 mos | [ADA Standards of Care (2025)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11635041/) |
| `glucose_prediabetes_range` | `glucose_fasting` | `100–125.9 mg/dL` | Routine follow-up | Primary Care / Preventive Medicine Physician | ~6 mos | [ADA Standards of Care (2025)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11635041/) |
| `hba1c_diabetes_range` | `hba1c` | `>= 6.5 %` | Discuss with a doctor soon | Primary Care Physician or Endocrinologist | ~3 mos | [ADA Standards of Care (2025)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11635041/) |
| `hba1c_prediabetes_range` | `hba1c` | `5.7–6.49 %` | Routine follow-up | Primary Care / Preventive Medicine Physician | ~6 mos | [ADA Standards of Care (2025)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11635041/) |
| `triglycerides_severe_pancreatitis_risk` | `triglycerides` | `>= 500 mg/dL` | Seek prompt medical advice | Physician / Lipid Specialist or Cardiologist | ~1–3 mos after intervention | [2018 AHA/ACC Cholesterol Guideline](https://pmc.ncbi.nlm.nih.gov/articles/PMC7403606/) |
| `triglycerides_high` | `triglycerides` | `200–499.9 mg/dL` | Discuss with a doctor soon | Primary Care Physician or Preventive Cardiologist | ~3 mos | [NHLBI / NCEP ATP III](https://www.nhlbi.nih.gov/health/high-blood-triglycerides) |
| `triglycerides_borderline_high` | `triglycerides` | `150–199.9 mg/dL` | Routine follow-up | Primary Care Physician | ~6 mos | [NHLBI / NCEP ATP III](https://www.nhlbi.nih.gov/health/high-blood-triglycerides) |
| `ldl_very_high` | `cholesterol_ldl` | `>= 190 mg/dL` | Discuss with a doctor soon | Preventive Cardiologist or Lipid Specialist | ~3 mos | [2018 AHA/ACC Cholesterol Guideline](https://pmc.ncbi.nlm.nih.gov/articles/PMC7403606/) |
| `ldl_high` | `cholesterol_ldl` | `160–189.9 mg/dL` | Discuss with a doctor soon | Primary Care Physician or Cardiologist | ~3–6 mos | [NHLBI / NCEP ATP III](https://www.nhlbi.nih.gov/health/blood-cholesterol) |
| `ldl_borderline_high` | `cholesterol_ldl` | `130–159.9 mg/dL` | Routine follow-up | Primary Care Physician | ~6 mos | [NHLBI / NCEP ATP III](https://www.nhlbi.nlm.nih.gov/health/blood-cholesterol) |
| `total_cholesterol_high` | `cholesterol_total` | `>= 240 mg/dL` | Discuss with a doctor soon | Primary Care Physician or Cardiologist | ~3–6 mos | [NHLBI / NCEP ATP III](https://www.nhlbi.nlm.nih.gov/health/blood-cholesterol) |
| `total_cholesterol_borderline` | `cholesterol_total` | `200–239.9 mg/dL` | Routine follow-up | Primary Care Physician | ~6 mos | [NHLBI / NCEP ATP III](https://www.nhlbi.nih.gov/health/blood-cholesterol) |
| `hdl_low_sex_specific` | `cholesterol_hdl` | `< 40 mg/dL` (M) / `< 50 mg/dL` (F) | Routine follow-up | Primary Care Physician | ~6 mos | [NHLBI / NCEP ATP III](https://www.nhlbi.nih.gov/health/blood-cholesterol) |
| `hemoglobin_severe_anaemia` | `hemoglobin` | `< 8.0 g/dL` (`< 80 g/L`) | Seek prompt medical advice | Physician / Urgent Medical Clinic or Hematologist | Prompt review; repeat 2–4 wks | [WHO Haemoglobin Cutoffs Guideline (2024)](https://www.who.int/publications/i/item/9789240088542) |
| `hemoglobin_moderate_anaemia` | `hemoglobin` | `8.0–10.9 g/dL` | Discuss with a doctor soon | Primary Care Physician / General Medicine | ~2–3 mos | [WHO Haemoglobin Cutoffs Guideline (2024)](https://www.who.int/publications/i/item/9789240088542) |
| `hemoglobin_mild_anaemia` | `hemoglobin` | `11.0–12.9` (M) / `11.0–11.9 g/dL` (F) | Routine follow-up | Primary Care Physician | ~3 mos | [WHO Haemoglobin Cutoffs Guideline (2024)](https://www.who.int/publications/i/item/9789240088542) |
| `platelets_severe_thrombocytopenia` | `platelets` | `< 50 × 10³/µL` | Seek prompt medical advice | Physician / Urgent Care or Hematologist | Prompt review & repeat CBC within days | [NHLBI - Thrombocytopenia](https://www.nhlbi.nih.gov/health/thrombocytopenia) |
| `platelets_low` | `platelets` | `50–149.9 × 10³/µL` | Discuss with a doctor soon | Primary Care Physician or Hematologist | ~1 mo | [NHLBI - Thrombocytopenia](https://www.nhlbi.nih.gov/health/thrombocytopenia) |
| `wbc_low_out_of_range` | `wbc` | `< 4.5 × 10³/µL` | Routine follow-up | Primary Care Physician | ~1–3 mos | [MedlinePlus - WBC Test](https://medlineplus.gov/lab-tests/white-blood-count-wbc/) |
| `wbc_high_out_of_range` | `wbc` | `> 11.0 × 10³/µL` | Routine follow-up | Primary Care Physician | ~1–3 mos | [MedlinePlus - WBC Test](https://medlineplus.gov/lab-tests/white-blood-count-wbc/) |
| `egfr_severe_g4_g5` | `egfr` | `< 30 mL/min/1.73m²` | Seek prompt medical advice | Nephrologist (Kidney Specialist) | Prompt referral; ~1–3 mos | [KDIGO 2024 CKD Guideline](https://pubmed.ncbi.nlm.nih.gov/38490803/) |
| `egfr_moderate_g3` | `egfr` | `30–59.9 mL/min/1.73m²` | Discuss with a doctor soon | Primary Care Physician / Nephrology input | ~3 mos (confirm chronicity) | [KDIGO 2024 CKD Guideline](https://pubmed.ncbi.nlm.nih.gov/38490803/) |
| `creatinine_above_reference` | `creatinine` | `> 1.3 mg/dL` (M) / `> 1.1 mg/dL` (F) | Discuss with a doctor soon | Primary Care Physician or Nephrologist | ~1–3 mos (with eGFR & uACR) | [MedlinePlus - Creatinine Test](https://medlineplus.gov/lab-tests/creatinine-test/) |
| `alt_severe_acute` | `alt_sgpt` | `> 495 U/L` (M) / `> 375 U/L` (F) (`> 15×` ULN) | Seek prompt medical advice | Physician / Urgent Clinic or Hepatologist | Immediate / same-day review | [ACG Abnormal Liver Chemistries](https://pubmed.ncbi.nlm.nih.gov/27995906/) |
| `alt_moderate_elevation` | `alt_sgpt` | `66–495 U/L` (M) / `50–375 U/L` (F) (`2–15×` ULN) | Discuss with a doctor soon | Primary Care or Gastroenterologist/Hepatologist | ~1–3 mos | [ACG Abnormal Liver Chemistries](https://pubmed.ncbi.nlm.nih.gov/27995906/) |
| `alt_borderline_elevation` | `alt_sgpt` | `33.1–65.9` (M) / `25.1–49.9 U/L` (F) (`1–2×` ULN) | Routine follow-up | Primary Care Physician | ~3 mos | [ACG Abnormal Liver Chemistries](https://pubmed.ncbi.nlm.nih.gov/27995906/) |
| `ast_moderate_elevation` | `ast_sgot` | `>= 66 U/L` (`>= 2×` ULN) | Discuss with a doctor soon | Primary Care or Gastroenterologist | ~1–3 mos | [MedlinePlus AST](https://medlineplus.gov/lab-tests/ast-test/) & [ACG](https://pubmed.ncbi.nlm.nih.gov/27995906/) |
| `ast_borderline_elevation` | `ast_sgot` | `33.1–65.9 U/L` | Routine follow-up | Primary Care Physician | ~3 mos | [MedlinePlus - AST Test](https://medlineplus.gov/lab-tests/ast-test/) |
| `bilirubin_total_elevated` | `bilirubin_total` | `> 1.2 mg/dL` | Routine follow-up | Primary Care or Gastroenterologist | ~3 mos | [MedlinePlus - Bilirubin Test](https://medlineplus.gov/lab-tests/bilirubin-blood-test/) |
| `crp_acute_repeat` | `crp` | `> 10.0 mg/L` | Discuss with a doctor soon | Primary Care Physician | ~2 wks after recovery / ~1 mo | [CDC/AHA Pearson et al. (2003)](https://pubmed.ncbi.nlm.nih.gov/12551878/) |
| `crp_elevated_cv_risk` | `crp` | `3.01–10.0 mg/L` | Discuss with a doctor soon | Primary Care or Preventive Cardiologist | ~3 mos | [CDC/AHA Pearson et al. (2003)](https://pubmed.ncbi.nlm.nih.gov/12551878/) |
| `phenoage_missing_markers` | Any missing of 9 PhenoAge markers | Confirmed count `< 9` of 9 | Routine follow-up | Primary Care / Preventive Medicine Physician | Next scheduled checkup (~3–6 mos) | [Levine ME et al., Aging (2018)](https://pmc.ncbi.nlm.nih.gov/articles/PMC5940111/) |

---

## Omitted Thresholds Marked `"unverified"`

Per rule-governance requirements, we **only** activate deterministic rules backed by a direct, verifiable primary guideline or national health authority citation. The following canonical biomarkers or secondary flags are **omitted from `next_steps_rules.json` and marked `"unverified"`** as standalone escalation triggers:

- **`bun` (Blood Urea Nitrogen) — `unverified`:** While general laboratory reference ranges exist (`~6–20 mg/dL` on MedlinePlus), no standalone action or escalation cutoff is verified from primary nephrology guidelines (KDIGO 2024 defines staging and referral using **eGFR** and **uACR**, as BUN fluctuates with hydration, diet, and catabolic state).
- **`uric_acid` — `unverified`:** Thresholds for intervening on isolated/asymptomatic hyperuricemia vary across specialty guidelines without a single consensus primary-care screening action cutoff.
- **`alp` (Alkaline Phosphatase) — `unverified`:** Total serum ALP requires isoenzyme/GGT context (bone vs. hepatobiliary) and assay-specific ULNs; no universal standalone primary-guideline quantitative tier was verified.
- **`mcv`, `rdw`, `lymphocyte_pct`, `albumin`, `sodium`, `potassium` — `unverified` as standalone rules:** Interpreting mild variations in red-cell indices (`MCV`, `RDW`), `lymphocyte_pct`, `albumin`, or serum electrolytes without clinical history/ferritin/B12/ECG context lacks a reliable standalone primary-guideline triage threshold. (`albumin`, `mcv`, `rdw`, `lymphocyte_pct`, and `alp` still participate in the `phenoage_missing_markers` completeness check.)

---

## Client-Side Teleconsult Service Link

- **India National Telemedicine Service (`eSanjeevani OPD`):** [`https://esanjeevani.mohfw.gov.in/`](https://esanjeevani.mohfw.gov.in/) — verified live (`HTTP 200`, Ministry of Health & Family Welfare, Government of India / C-DAC Mohali) for free patient-to-doctor OPD teleconsultations. Linked strictly as an external referral resource; Healthspan Passport transmits zero data externally when users prepare a client-side teleconsult summary.
