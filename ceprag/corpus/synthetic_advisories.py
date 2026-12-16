"""Synthetic regulatory advisories (ADV-2025-01 .. ADV-2026-04).

Each advisory is newer than, and explicitly supersedes, the relevant instruction in one
or more hospital SOPs (10 intentional temporal-conflict pairs, see report Table II).
"""

COMMON = dict(category="regulatory_advisory",
              authority="National Medicines Safety Advisory (synthetic)",
              authority_rank=3, is_synthetic=True,
              source="Synthetic regulatory advisory authored for IE-473 CEP")

ADVISORIES: list[dict] = [
    dict(
        doc_id="ADV-2025-01",
        title="Rivaroxaban Renal Dosing Safety Update",
        effective_date="2025-11-03", published_date="2025-11-03", version="1.0",
        supersedes=["SOP-PH-002", "SOP-PH-003"],
        supersedes_sections=["SOP-PH-002 section 4 Table 3a rivaroxaban row; SOP-PH-003 section 4"],
        entities=["rivaroxaban"], tags=["rivaroxaban", "anticoagulation", "renal", "safety"],
        body="""
## 1. Summary
This advisory revises the renal dosing of rivaroxaban for the prevention of stroke in
nonvalvular atrial fibrillation and for the treatment of venous thromboembolism. It
supersedes the rivaroxaban row of SOP-PH-002 section 4 Table 3a and the rivaroxaban
instructions in SOP-PH-003 section 4.

## 2. Revised Recommendation
**Table 1: Revised rivaroxaban renal dosing**
| CrCl band | Superseded SOP-PH-002 instruction | Revised requirement effective 2025-11-03 |
| --- | --- | --- |
| 60 mL/min or higher | 20 mg once daily | 20 mg once daily with the evening meal |
| 50-59 mL/min | 20 mg once daily | 20 mg once daily with the evening meal |
| 30-49 mL/min | 20 mg once daily | 15 mg once daily with the evening meal |
| 15-29 mL/min | 15 mg once daily | 15 mg once daily with the evening meal |
| Below 15 mL/min | Avoid | Avoid |

The 20 mg once daily instruction for CrCl 30-49 mL/min in SOP-PH-002 is revoked. The
maximum approved maintenance dose for any patient with CrCl below 50 mL/min is 15 mg once
daily.

## 3. Rationale
Post-marketing pharmacokinetic data show that exposure is increased by approximately 50
percent in patients with moderate renal impairment. The 15 mg dose maintains efficacy while
reducing major bleeding events in this population.

## 4. Implementation
Hospital formularies must update the rivaroxaban row of the renal dose adjustment formulary
within 30 days. Prescriptions written at the superseded 20 mg dose for CrCl 30-49 mL/min
must be amended by the verifying pharmacist.
"""),

    dict(
        doc_id="ADV-2025-02",
        title="Metformin and Reduced Kidney Function: Revised Initiation and Dose Thresholds",
        effective_date="2025-06-15", published_date="2025-06-15", version="1.0",
        supersedes=["SOP-PH-002", "SOP-PH-006"],
        supersedes_sections=["SOP-PH-006 section 2 and 3; SOP-PH-002 section 5"],
        entities=["metformin"], tags=["metformin", "diabetes", "renal", "safety"],
        body="""
## 1. Summary
This advisory updates the initiation threshold, maximum dose and monitoring requirements for
metformin in patients with reduced kidney function. It supersedes the initiation threshold
and dose limits in SOP-PH-006 section 2 and the metformin instructions in SOP-PH-002.

## 2. Revised Recommendation
**Table 1: Revised metformin requirements**
| Parameter | Superseded SOP-PH-006 instruction | Revised requirement effective 2025-06-15 |
| --- | --- | --- |
| Initiation threshold | Initiate if eGFR 30 mL/min/1.73 m2 or higher | Do not initiate if eGFR below 45 mL/min/1.73 m2 |
| Contraindication | eGFR below 30 mL/min/1.73 m2 | eGFR below 30 mL/min/1.73 m2 (unchanged) |
| Maximum daily dose if eGFR 30-44 | 2000 mg per day | 1000 mg per day |
| Monitoring | eGFR every 12 months | eGFR every 3 months when eGFR is 30-44 mL/min/1.73 m2 |

Patients already taking metformin whose eGFR falls to 30-44 mL/min/1.73 m2 may continue at
a maximum of 1000 mg per day if renal function remains stable. Metformin must be
discontinued when eGFR falls below 30 mL/min/1.73 m2.

## 3. Rationale
Lactic acidosis risk increases as kidney function declines. Initiating metformin at eGFR
30-44 mL/min/1.73 m2 has been associated with a higher rate of lactic acidosis in
observational cohorts.

## 4. Implementation
Prescribers must document the eGFR at initiation. Pharmacists must reduce the dose of any
patient on more than 1000 mg daily with eGFR 30-44 mL/min/1.73 m2 within 14 days.
"""),

    dict(
        doc_id="ADV-2026-01",
        title="Vancomycin Therapeutic Monitoring: Revised AUC Target and Loading Dose",
        effective_date="2026-02-20", published_date="2026-02-20", version="1.0",
        supersedes=["SOP-PH-011"],
        supersedes_sections=["SOP-PH-011 section 2, 3 and 4"],
        entities=["vancomycin"], tags=["vancomycin", "antibiotic", "tDM", "safety"],
        body="""
## 1. Summary
This advisory revises the vancomycin loading dose, the AUC24 therapeutic target and the
monitoring schedule for serious methicillin-resistant Staphylococcus aureus infections. It
supersedes SOP-PH-011 sections 2, 3 and 4.

## 2. Revised Recommendation
**Table 1: Revised vancomycin dosing parameters**
| Parameter | Superseded SOP-PH-011 instruction | Revised requirement effective 2026-02-20 |
| --- | --- | --- |
| Loading dose for serious infection | 20 mg/kg actual body weight, maximum 2000 mg | 25-30 mg/kg actual body weight, maximum 3000 mg |
| AUC24 target | 400-600 mg.h/L | 400-550 mg.h/L |
| Trough-only monitoring | Accept trough 15-20 mcg/mL | Not recommended; AUC-guided dosing is required |
| Serum creatinine monitoring | Every 48 hours | Every 24 hours with AUC review |

The loading dose is infused over 2 hours. The maintenance dose table in SOP-PH-011 section 3
remains in use, but doses are adjusted to the revised AUC24 target of 400-550 mg.h/L.

## 3. Rationale
An AUC24 above 550 mg.h/L is associated with a two-fold increase in acute kidney injury
without additional clinical benefit. Bayesian AUC estimation is now available at all
hospital sites.

## 4. Implementation
Pharmacy must update the vancomycin order sets to reflect the 25-30 mg/kg loading dose and
the 400-550 mg.h/L target. Trough-only protocols are withdrawn.
"""),

    dict(
        doc_id="ADV-2025-03",
        title="Apixaban Dose Reduction Criteria Clarification",
        effective_date="2025-08-12", published_date="2025-08-12", version="1.0",
        supersedes=["SOP-PH-003"],
        supersedes_sections=["SOP-PH-003 section 3"],
        entities=["apixaban"], tags=["apixaban", "anticoagulation", "renal", "dosing"],
        body="""
## 1. Summary
This advisory clarifies the criteria for apixaban dose reduction in nonvalvular atrial
fibrillation and supersedes the dose reduction criteria in SOP-PH-003 section 3.

## 2. Revised Recommendation
**Table 1: Revised apixaban dose reduction criteria**
| Scenario | Superseded SOP-PH-003 instruction | Revised requirement effective 2025-08-12 |
| --- | --- | --- |
| One of three criteria present | Reduce to 2.5 mg twice daily | Standard dose 5 mg twice daily |
| Two or three of three criteria present | Reduce to 2.5 mg twice daily | Reduce to 2.5 mg twice daily |
| Hemodialysis | 5 mg twice daily | 5 mg twice daily; 2.5 mg twice daily if age 80 years or older or weight 60 kg or less |

The three criteria are: age 80 years or older; body weight 60 kg or less; serum creatinine
1.5 mg/dL or higher. Dose reduction to 2.5 mg twice daily is now required only when at least
TWO of the three criteria are present. Patients with only one criterion should receive the
standard dose of 5 mg twice daily.

## 3. Rationale
Prescribing data show that patients with a single criterion were frequently underdosed,
with no reduction in bleeding events and a possible increase in stroke risk.

## 4. Implementation
Prescribers should review all patients currently receiving apixaban 2.5 mg twice daily and
escalate to 5 mg twice daily if only one criterion is present.
"""),

    dict(
        doc_id="ADV-2025-04",
        title="Colchicine and CYP3A4 or P-glycoprotein Inhibitors: Revised Contraindication",
        effective_date="2025-09-30", published_date="2025-09-30", version="1.0",
        supersedes=["SOP-PH-017"],
        supersedes_sections=["SOP-PH-017 section 3"],
        entities=["colchicine", "clarithromycin", "diltiazem", "verapamil"],
        tags=["colchicine", "gout", "interaction", "safety"],
        body="""
## 1. Summary
This advisory revises colchicine dosing with CYP3A4 and P-glycoprotein inhibitors and
supersedes the interaction table in SOP-PH-017 section 3.

## 2. Revised Recommendation
**Table 1: Revised colchicine interaction management**
| Scenario | Superseded SOP-PH-017 instruction | Revised requirement effective 2025-09-30 |
| --- | --- | --- |
| Colchicine with clarithromycin | Reduce colchicine to 0.3 mg once daily | Contraindicated: do not coadminister colchicine and clarithromycin |
| Colchicine with ketoconazole or itraconazole | Reduce colchicine to 0.3 mg once daily | Contraindicated: do not coadminister |
| Colchicine with diltiazem for acute flare | 0.6 mg then 0.3 mg 1 h later | 1.2 mg then 0.6 mg 1 h later; no repeat dose for 3 days |
| Colchicine prophylaxis with diltiazem | 0.3 mg twice daily | 0.3 mg once daily |
| Colchicine with CrCl below 30 mL/min | Avoid | Avoid (unchanged) |

## 3. Rationale
Fatal colchicine toxicity has been reported with strong CYP3A4 and P-glycoprotein inhibitors
even at reduced doses. Coadministration with clarithromycin, ketoconazole or itraconazole is
therefore contraindicated.

## 4. Implementation
Pharmacists must reject orders combining colchicine with clarithromycin and contact the
prescriber to select an alternative antibiotic.
"""),

    dict(
        doc_id="ADV-2026-02",
        title="Gabapentin Renal Dosing Update for Severe and End-Stage Kidney Disease",
        effective_date="2026-03-10", published_date="2026-03-10", version="1.0",
        supersedes=["SOP-PH-014", "SOP-PH-002"],
        supersedes_sections=["SOP-PH-014 section 2; SOP-PH-002 section 5 Table 3b gabapentin row"],
        entities=["gabapentin"], tags=["gabapentin", "renal", "dosing", "safety"],
        body="""
## 1. Summary
This advisory updates gabapentin dosing for patients with severe and end-stage kidney
disease and supersedes the gabapentin table in SOP-PH-014 section 2 and the gabapentin row
of SOP-PH-002 Table 3b.

## 2. Revised Recommendation
**Table 1: Revised gabapentin renal dosing**
| CrCl band | Superseded SOP-PH-014 instruction | Revised requirement effective 2026-03-10 |
| --- | --- | --- |
| 60 mL/min or higher | 300-1200 mg three times daily | 300-1200 mg three times daily (unchanged) |
| 30-59 mL/min | 300-600 mg once or twice daily | 300 mg once daily |
| 15-29 mL/min | 300 mg once daily | 200 mg once daily |
| Below 15 mL/min | Avoid | 100 mg once daily |

Patients on hemodialysis receive 100 mg once daily, with an additional 100 mg after each
dialysis session on dialysis days.

## 3. Rationale
Gabapentin is renally cleared and accumulation causes sedation, confusion and falls.
The lower doses maintain therapeutic exposure in severe kidney disease while allowing
treatment of neuropathic pain in patients who were previously untreated.

## 4. Implementation
The hospital electronic order sets must replace the "avoid below 15" instruction with
100 mg once daily. Patients on hemodialysis require a documented post-dialysis dose.
"""),

    dict(
        doc_id="ADV-2025-05",
        title="NSAID Use in Chronic Kidney Disease: Revised Avoidance Threshold",
        effective_date="2025-10-01", published_date="2025-10-01", version="1.0",
        supersedes=["SOP-PH-020"],
        supersedes_sections=["SOP-PH-020 section 2"],
        entities=["ibuprofen", "naproxen", "ketorolac", "diclofenac", "celecoxib", "nsaid"],
        tags=["nsaid", "renal", "aki", "safety"],
        body="""
## 1. Summary
This advisory strengthens restrictions on NSAID use in chronic kidney disease and supersedes
the restrictions table in SOP-PH-020 section 2.

## 2. Revised Recommendation
**Table 1: Revised NSAID restrictions**
| Parameter | Superseded SOP-PH-020 instruction | Revised requirement effective 2025-10-01 |
| --- | --- | --- |
| eGFR threshold for avoidance | Avoid NSAIDs if eGFR below 30 mL/min/1.73 m2 | Avoid NSAIDs if eGFR below 45 mL/min/1.73 m2 |
| Concomitant RAAS blocker and diuretic | Allowed with daily creatinine monitoring | Contraindicated: avoid the triple combination of NSAID, RAAS blocker and diuretic |
| Maximum duration if eGFR 45-59 | Up to 14 days | Maximum 3 days at the lowest effective dose |
| Preferred alternative | Paracetamol up to 4 g per day | Paracetamol up to 3 g per day if eGFR below 45 mL/min/1.73 m2 |

## 3. Rationale
Observational data show a three-fold increase in acute kidney injury with NSAID use at eGFR
30-44 mL/min/1.73 m2 and a marked increase with the triple combination of NSAID, ACE
inhibitor or angiotensin receptor blocker, and diuretic.

## 4. Implementation
Pharmacy and therapeutics must update the renal dose alert rules to trigger NSAID review
when eGFR is below 45 mL/min/1.73 m2.
"""),

    dict(
        doc_id="ADV-2026-03",
        title="Digoxin Therapeutic Range and Renal Loading Dose Revision",
        effective_date="2026-01-22", published_date="2026-01-22", version="1.0",
        supersedes=["SOP-PH-015"],
        supersedes_sections=["SOP-PH-015 section 3 and 4"],
        entities=["digoxin"], tags=["digoxin", "cardiology", "renal", "monitoring"],
        body="""
## 1. Summary
This advisory revises the target serum digoxin concentration and loading dose in patients
with reduced kidney function and supersedes SOP-PH-015 sections 3 and 4.

## 2. Revised Recommendation
**Table 1: Revised digoxin monitoring and dosing**
| Parameter | Superseded SOP-PH-015 instruction | Revised requirement effective 2026-01-22 |
| --- | --- | --- |
| Target serum digoxin concentration in heart failure | 0.5-1.0 ng/mL | 0.5-0.8 ng/mL |
| Loading dose if CrCl below 30 mL/min | 0.25 mg IV every 6 h for 3 doses | Avoid loading dose; start maintenance dosing only |
| Timing of first level | Day 7 after initiation | Day 5 and day 10 after initiation |
| Hold threshold | Above 1.2 ng/mL | Above 1.2 ng/mL (unchanged) |

## 3. Rationale
Serum concentrations above 0.8 ng/mL are associated with increased mortality in heart failure
with no added symptomatic benefit. Loading doses accumulate unpredictably in kidney
impairment.

## 4. Implementation
Laboratory reporting will flag digoxin results above 0.8 ng/mL for heart failure patients.
Pharmacists should review all digoxin orders for CrCl below 30 mL/min.
"""),

    dict(
        doc_id="ADV-2025-06",
        title="Allopurinol Initiation, Dose Limits and HLA-B*5801 Screening Update",
        effective_date="2025-07-07", published_date="2025-07-07", version="1.0",
        supersedes=["SOP-PH-018"],
        supersedes_sections=["SOP-PH-018 section 2"],
        entities=["allopurinol"], tags=["allopurinol", "gout", "renal", "safety", "hla"],
        body="""
## 1. Summary
This advisory updates allopurinol starting doses, maximum doses in chronic kidney disease,
the urate target and HLA-B*5801 screening requirements. It supersedes the allopurinol
instructions in SOP-PH-018 section 2.

## 2. Revised Recommendation
**Table 1: Revised allopurinol requirements**
| Parameter | Superseded SOP-PH-018 instruction | Revised requirement effective 2025-07-07 |
| --- | --- | --- |
| Starting dose in chronic kidney disease | 300 mg daily | 100 mg daily |
| Maximum dose if CrCl 30-59 mL/min | 300 mg per day | 200 mg per day |
| HLA-B*5801 screening | Optional | Mandatory before initiation in patients of Han Chinese, Thai or Korean descent |
| Target serum urate | Below 6.5 mg/dL | Below 6.0 mg/dL |

## 3. Rationale
Starting allopurinol at 300 mg daily in chronic kidney disease increases the risk of
allopurinol hypersensitivity syndrome. Slow titration from 100 mg daily is as effective for
urate lowering and reduces severe cutaneous reactions.

## 4. Implementation
Prescribers must document HLA-B*5801 status before allopurinol initiation in the specified
populations and order the test if not previously performed.
"""),

    dict(
        doc_id="ADV-2026-04",
        title="Peri-contrast Metformin Hold and Hydration Thresholds Update",
        effective_date="2026-04-05", published_date="2026-04-05", version="1.0",
        supersedes=["SOP-PH-010", "SOP-PH-006"],
        supersedes_sections=["SOP-PH-010 section 2; SOP-PH-006 section 3"],
        entities=["metformin", "iodinated contrast"], tags=["contrast", "metformin", "aki", "safety"],
        body="""
## 1. Summary
This advisory revises the thresholds for holding metformin before iodinated contrast and for
prophylactic hydration. It supersedes the corresponding instructions in SOP-PH-010 section 2
and SOP-PH-006 section 3.

## 2. Revised Recommendation
**Table 1: Revised peri-contrast requirements**
| Parameter | Superseded SOP-PH-010 instruction | Revised requirement effective 2026-04-05 |
| --- | --- | --- |
| Hold metformin before iodinated contrast | Hold if eGFR below 45 mL/min/1.73 m2 | Hold only if eGFR below 30 mL/min/1.73 m2 or acute kidney injury |
| Restart metformin after contrast | 48 h after contrast | 48 h after contrast if renal function is stable |
| Prophylactic IV hydration | eGFR below 60 mL/min/1.73 m2 | eGFR below 45 mL/min/1.73 m2, or eGFR below 60 with diabetes mellitus |
| Nephrotoxic drugs peri-contrast | Withhold NSAIDs and diuretics 24 h before and after | Withhold NSAIDs and diuretics 24 h before and after (unchanged) |

## 3. Rationale
The risk of contrast-associated acute kidney injury at eGFR 30-44 mL/min/1.73 m2 is low
with modern low-osmolality contrast, and unnecessary metformin holds can lead to
hyperglycemia.

## 4. Implementation
Radiology order sets must be updated to hold metformin only when eGFR is below 30
mL/min/1.73 m2 or acute kidney injury is present.
"""),
]
