"""Synthetic hospital SOPs (part A: SOP-PH-001 .. SOP-PH-011).

These documents are *authored for the CEP* (clearly flagged ``is_synthetic: true``)
to emulate realistic internal hospital policy: versioned, committee-approved,
with effective dates, embedded dosing tables and references to regulatory
advisories.  Several SOPs intentionally contain outdated thresholds that are
later superseded by the regulatory advisories in ``synthetic_advisories.py``.
"""

COMMON = dict(category="hospital_sop",
              authority="Hospital Pharmacy & Therapeutics Committee",
              authority_rank=1, is_synthetic=True,
              source="Synthetic hospital SOP authored for IE-473 CEP")

SOP_A: list[dict] = [
    dict(
        doc_id="SOP-PH-001",
        title="Renal Function Assessment and Cockcroft-Gault Estimation",
        effective_date="2022-01-10", published_date="2022-01-10", version="2.0",
        entities=["renal function", "crcl"], tags=["renal", "assessment", "definitions"],
        body="""
## 1. Purpose and Scope
This standard operating procedure defines how clinical pharmacists and prescribers estimate
kidney function, classify the degree of renal impairment, and determine which dosing band
applies to a medication order. It applies to all adult inpatients and outpatients aged 18
years or older at the hospital.

## 2. Creatinine Clearance Estimation
Renal function for drug dosing is estimated with the Cockcroft-Gault equation using a
serum creatinine (SCr) that is no older than 48 hours:

CrCl (mL/min) = [(140 - age in years) x weight (kg)] / [72 x SCr (mg/dL)]

Multiply the result by 0.85 for female patients.

## 3. Body Weight Selection
| Patient characteristic | Weight used in Cockcroft-Gault |
| --- | --- |
| BMI under 30 kg/m2 | Actual body weight |
| BMI 30 kg/m2 or higher | Adjusted body weight = IBW + 0.4 x (ABW - IBW) |
| Amputation or edema | Documented dry weight or estimated lean weight |
| Underweight (BMI under 18.5) | Actual body weight |

## 4. Renal Impairment Bands
| CrCl (mL/min) | Band | Required action |
| --- | --- | --- |
| 60 or higher | Normal or mild impairment | Standard dosing; no renal adjustment |
| 50-59 | Mild impairment | Pharmacist review of high-alert medications |
| 30-49 | Moderate impairment | Dose adjustment per renal formulary SOP-PH-002 |
| 15-29 | Severe impairment | Dose adjustment and mandatory pharmacist review |
| Below 15 | Kidney failure | Avoid renally cleared drugs where possible; nephrology consult |

## 5. Documentation
The estimated CrCl, the weight used, and the dosing band must be recorded in the electronic
medication record at the time of order verification. Serum creatinine is repeated at least
every 48 hours for patients receiving high-alert renally cleared drugs.
"""),

    dict(
        doc_id="SOP-PH-002",
        title="Renal Dose Adjustment Formulary for High-Alert Medications",
        effective_date="2023-04-10", published_date="2023-04-10", version="3.2",
        entities=["rivaroxaban", "apixaban", "dabigatran", "enoxaparin", "vancomycin", "gentamicin",
                  "colchicine", "allopurinol", "digoxin", "gabapentin", "pregabalin"],
        tags=["renal", "formulary", "dosing", "high-alert"],
        body="""
## 1. Purpose
This formulary lists the approved renal dose adjustments for high-alert medications at the
hospital. Dosing bands follow SOP-PH-001: CrCl 60 or higher, 50-59, 30-49, 15-29 and below 15
mL/min. Where a national regulatory advisory has been issued, the advisory takes precedence
over this formulary until the formulary is formally revised.

## 2. General Rules
- Always confirm the dosing band against a current serum creatinine before ordering.
- Rivaroxaban 15 mg and 20 mg tablets must be taken with the evening meal.
- Apixaban dose reduction follows SOP-PH-003 (anticoagulation in CKD).
- Vancomycin and gentamicin dosing are further detailed in SOP-PH-011 and SOP-PH-012.
- Do not crush or split enteric-coated or extended-release formulations.

## 3. Prescribing Checks
Before verification the pharmacist confirms the indication, the CrCl band, the weight used,
and any interacting medications listed in SOP-PH-007. Orders that fall outside this formulary
require documented nephrology or infectious diseases approval.

## 4. Table 3a: Anticoagulants and Hematology Agents
| Drug | CrCl 60 or higher | CrCl 50-59 | CrCl 30-49 | CrCl 15-29 | CrCl below 15 or dialysis |
| --- | --- | --- | --- | --- | --- |
| Rivaroxaban | 20 mg once daily | 20 mg once daily | 20 mg once daily | 15 mg once daily | Avoid |
| Apixaban | 5 mg twice daily | 5 mg twice daily | 5 mg twice daily | 5 mg twice daily | 5 mg twice daily |
| Dabigatran | 150 mg twice daily | 150 mg twice daily | 150 mg twice daily | 75 mg twice daily | Avoid |
| Enoxaparin (treatment) | 1 mg/kg SC every 12 h | 1 mg/kg SC every 12 h | 1 mg/kg SC every 12 h | 1 mg/kg SC every 24 h | 1 mg/kg SC every 24 h with anti-Xa monitoring |

## 5. Table 3b: Antimicrobials, Analgesics and Other High-Alert Agents
| Drug | CrCl 60 or higher | CrCl 50-59 | CrCl 30-49 | CrCl 15-29 | CrCl below 15 or dialysis |
| --- | --- | --- | --- | --- | --- |
| Vancomycin | 15 mg/kg every 12 h | 15 mg/kg every 12 h | 15 mg/kg every 24 h | 10 mg/kg every 24 h | Loading dose then redose by levels |
| Gentamicin | 5 mg/kg every 24 h | 5 mg/kg every 24 h | 5 mg/kg every 36 h | 5 mg/kg every 48 h | 5 mg/kg once then levels |
| Colchicine | 1.2 mg then 0.6 mg at 1 h | 1.2 mg then 0.6 mg at 1 h | 0.6 mg once, no repeat | 0.3 mg once daily | Avoid |
| Allopurinol | 300 mg daily | 300 mg daily | 300 mg daily | 200 mg daily | 100 mg daily |
| Digoxin | 0.25 mg daily | 0.25 mg daily | 0.125-0.25 mg daily | 0.125 mg daily | 0.0625-0.125 mg daily |
| Gabapentin | 300-1200 mg three times daily | 200-700 mg twice daily | 200-700 mg twice daily | 300 mg once daily | Avoid |
| Pregabalin | 150 mg twice daily | 100 mg twice daily | 75 mg twice daily | 25 mg twice daily | 25 mg once daily |

## 6. Revision History
| Version | Date | Summary |
| --- | --- | --- |
| 3.2 | 2023-04-10 | Updated gentamicin interval band and pregabalin columns |
| 3.1 | 2022-08-01 | Added apixaban dialysis dosing |
"""),

    dict(
        doc_id="SOP-PH-003",
        title="Anticoagulation Initiation and Management in Chronic Kidney Disease",
        effective_date="2022-11-20", published_date="2022-11-20", version="1.4",
        entities=["apixaban", "rivaroxaban", "dabigatran", "enoxaparin", "warfarin"],
        tags=["anticoagulation", "renal", "ckd", "dosing"],
        body="""
## 1. Purpose and Scope
This SOP standardises the choice and dosing of anticoagulants for adult patients with chronic
kidney disease (CKD), including atrial fibrillation, venous thromboembolism and peri-procedural
bridging. It applies to all prescribers and clinical pharmacists.

## 2. Agent Selection by Renal Function
For nonvalvular atrial fibrillation, apixaban is the preferred direct oral anticoagulant in
patients with CrCl below 30 mL/min. Rivaroxaban is avoided when CrCl is below 15 mL/min.
Dabigatran is avoided when CrCl is below 15 mL/min and is not recommended in dialysis.
Warfarin remains an option for mechanical valves and for patients with CrCl below 15 mL/min.

## 3. Apixaban Dose Reduction Criteria
Apixaban is reduced from 5 mg twice daily to 2.5 mg twice daily when ANY ONE of the following
criteria is present: age 80 years or older; body weight 60 kg or less; serum creatinine
1.5 mg/dL or higher. For patients on hemodialysis, apixaban 5 mg twice daily is used, with
2.5 mg twice daily reserved for patients aged 80 years or older or weighing 60 kg or less.

| Apixaban indication | Standard dose | Reduced dose | Criteria for reduction |
| --- | --- | --- | --- |
| Nonvalvular atrial fibrillation | 5 mg twice daily | 2.5 mg twice daily | Any ONE of: age 80 or older, weight 60 kg or less, SCr 1.5 mg/dL or higher |
| Hemodialysis | 5 mg twice daily | 2.5 mg twice daily | Age 80 or older or weight 60 kg or less |

## 4. Rivaroxaban in CKD
Rivaroxaban is dosed according to the renal formulary in SOP-PH-002. Atrial fibrillation
dosing requires a creatinine clearance above 50 mL/min for the 20 mg once daily dose; lower
clearances use 15 mg once daily with the evening meal.

## 5. Monitoring
Renal function is checked at baseline, at day 7, and at least every 3 months thereafter, or
sooner if there is an acute illness. Any new interacting medication triggers a pharmacist
interaction review per SOP-PH-007.
"""),

    dict(
        doc_id="SOP-PH-006",
        title="Metformin Prescribing in Reduced Kidney Function",
        effective_date="2022-09-01", published_date="2022-09-01", version="1.1",
        entities=["metformin"], tags=["metformin", "diabetes", "renal", "dosing"],
        body="""
## 1. Purpose
This SOP governs initiation, continuation and dose limits of metformin in patients with
reduced kidney function, and the peri-contrast holding policy.

## 2. Initiation and Dose Limits
Metformin may be initiated in patients with an estimated glomerular filtration rate (eGFR)
of 30 mL/min/1.73 m2 or higher. Metformin is contraindicated when eGFR is below 30
mL/min/1.73 m2. For patients already established on metformin whose eGFR falls to 30-44
mL/min/1.73 m2, the maximum total daily dose is 2000 mg.

| Parameter | Hospital instruction |
| --- | --- |
| Initiation threshold | Initiate if eGFR is 30 mL/min/1.73 m2 or higher |
| Contraindication | eGFR below 30 mL/min/1.73 m2 |
| Maximum daily dose if eGFR 30-44 | 2000 mg per day |
| Maximum daily dose if eGFR 45 or higher | 2550 mg per day |
| Monitoring | eGFR every 12 months |
| Hold before iodinated contrast | Hold if eGFR below 45 mL/min/1.73 m2 |

## 3. Contrast and Acute Illness
Metformin is withheld at the time of iodinated contrast administration when eGFR is below
45 mL/min/1.73 m2 and restarted 48 hours later after renal function is confirmed stable.
During acute illness with dehydration or suspected acute kidney injury, metformin is held
and reviewed daily.

## 4. Documentation
The eGFR, the daily dose and the review date are recorded in the medication record. A
pharmacist reviews all metformin orders when eGFR is below 45 mL/min/1.73 m2.
"""),

    dict(
        doc_id="SOP-PH-004",
        title="Peri-procedural Anticoagulation Interruption and Bridging",
        effective_date="2023-06-01", published_date="2023-06-01", version="2.1",
        entities=["rivaroxaban", "apixaban", "dabigatran", "enoxaparin", "warfarin"],
        tags=["anticoagulation", "procedure", "perioperative"],
        body="""
## 1. Purpose
This SOP specifies when direct oral anticoagulants and enoxaparin are interrupted before
elective procedures and when bridging with parenteral heparin is required.

## 2. Interruption Intervals
| Anticoagulant | Renal function | Low bleeding risk procedure | High bleeding risk procedure |
| --- | --- | --- | --- |
| Rivaroxaban | CrCl 30 or higher | Hold 24 h before | Hold 48 h before |
| Rivaroxaban | CrCl below 30 | Hold 48 h before | Hold 48 h before |
| Apixaban | Any CrCl | Hold 24 h before | Hold 48 h before |
| Dabigatran | CrCl 60 or higher | Hold 24 h before | Hold 48 h before |
| Dabigatran | CrCl 30-59 | Hold 48 h before | Hold 72 h before |
| Enoxaparin (therapeutic) | Any CrCl | Hold 24 h before | Hold 24 h before |
| Enoxaparin (prophylactic) | Any CrCl | Hold 12 h before | Hold 12 h before |

## 3. Bridging
Bridging with therapeutic heparin is not required for most patients on a direct oral
anticoagulant. Bridging is considered for mechanical valves or recent stroke with high
thromboembolic risk, in consultation with cardiology or hematology.

## 4. Restart After Procedure
Anticoagulation is restarted 24 hours after a low bleeding risk procedure and 48-72 hours
after a high bleeding risk procedure, once haemostasis is secure. For neuraxial anaesthesia
follow the regional anaesthesia society guidance.
"""),

    dict(
        doc_id="SOP-PH-005",
        title="Anticoagulation Reversal Protocol",
        effective_date="2024-01-15", published_date="2024-01-15", version="1.2",
        entities=["apixaban", "rivaroxaban", "dabigatran", "enoxaparin", "warfarin"],
        tags=["anticoagulation", "reversal", "bleeding", "emergency"],
        body="""
## 1. Purpose
This protocol guides reversal of anticoagulation in life-threatening bleeding or before
emergent surgery.

## 2. Reversal Agents
| Anticoagulant | Reversal agent | Dose | Monitoring |
| --- | --- | --- | --- |
| Apixaban or rivaroxaban | Andexanet alfa | Low dose 400 mg IV bolus then 480 mg infusion over 120 min if apixaban dose 5 mg or less or rivaroxaban dose 10 mg or less; high dose 800 mg bolus then 960 mg infusion for higher doses | Anti-Xa level and clinical haemostasis |
| Dabigatran | Idarucizumab | 5 g IV as two 2.5 g vials | Activated partial thromboplastin time and clinical response |
| Enoxaparin | Protamine sulfate | 1 mg protamine per 1 mg enoxaparin if within 8 h of last dose; maximum 50 mg | Anti-Xa level |
| Warfarin | Vitamin K plus 4F-PCC | Vitamin K 10 mg IV plus 4F-PCC 25-50 units/kg | INR at 30 min and 6 h |

## 3. General Measures
Apply direct pressure, activate the major haemorrhage protocol, and involve hematology and
critical care immediately. Andexanet alfa is restricted to life-threatening bleeding; for
non-life-threatening bleeding hold the anticoagulant and give tranexamic acid where not
contraindicated.

## 4. Documentation
Document the last anticoagulant dose, time of administration, renal function, and the
reversal agent dose in the emergency record.
"""),

    dict(
        doc_id="SOP-PH-007",
        title="Drug Interaction Screening: CYP3A4 and P-glycoprotein Perpetrators",
        effective_date="2023-08-22", published_date="2023-08-22", version="2.0",
        entities=["rivaroxaban", "apixaban", "dabigatran", "clarithromycin", "ketoconazole",
                  "rifampin", "diltiazem", "verapamil", "amiodarone"],
        tags=["interaction", "cyp3a4", "pgp", "anticoagulation"],
        body="""
## 1. Purpose
This SOP requires pharmacists to screen for clinically significant CYP3A4 and P-glycoprotein
(P-gp) interactions before verifying direct oral anticoagulant orders.

## 2. Interaction Table
| Perpetrator drug | Class | Rivaroxaban | Apixaban | Dabigatran |
| --- | --- | --- | --- | --- |
| Ketoconazole or itraconazole | Strong CYP3A4 and P-gp inhibitor | Avoid concomitant use | Reduce apixaban dose by 50 percent | No dose adjustment |
| Clarithromycin | Strong CYP3A4 and P-gp inhibitor | Avoid concomitant use | Reduce apixaban dose by 50 percent | No dose adjustment |
| Ritonavir | Strong CYP3A4 and P-gp inhibitor | Avoid concomitant use | Reduce apixaban dose by 50 percent | No dose adjustment |
| Diltiazem | Moderate CYP3A4 inhibitor | No dose adjustment | No dose adjustment | No dose adjustment |
| Amiodarone | Moderate P-gp inhibitor | No dose adjustment | No dose adjustment | Reduce dabigatran to 75 mg twice daily if CrCl 30-49 |
| Rifampin or carbamazepine | Strong CYP3A4 inducer | Avoid concomitant use | Avoid concomitant use | Avoid concomitant use |

## 3. Procedure
At order verification the pharmacist checks the active medication list for the perpetrators
above. When an interacting drug is identified, the prescriber is contacted and the
recommendation is documented. For apixaban, a 50 percent dose reduction means 2.5 mg twice
daily when the standard dose is 5 mg twice daily.

## 4. Escalation
If the interacting medication is already administered and the patient has bleeding signs,
activate the major haemorrhage pathway and follow SOP-PH-005.
"""),

    dict(
        doc_id="SOP-PH-008",
        title="Antimicrobial Renal Dosing Protocol",
        effective_date="2023-05-18", published_date="2023-05-18", version="1.3",
        entities=["cefepime", "meropenem", "levofloxacin", "ciprofloxacin",
                  "piperacillin-tazobactam", "trimethoprim-sulfamethoxazole"],
        tags=["antimicrobial", "renal", "dosing", "infection"],
        body="""
## 1. Purpose
This protocol standardises renal dose adjustment for commonly used intravenous and oral
antimicrobials at the hospital. Vancomycin and gentamicin are covered in SOP-PH-011 and
SOP-PH-012.

## 2. Dosing Table
| Antimicrobial | CrCl 60 or higher | CrCl 30-59 | CrCl 15-29 | CrCl below 15 or dialysis |
| --- | --- | --- | --- | --- |
| Cefepime | 2 g IV every 8 h | 2 g IV every 12 h | 2 g IV every 24 h | 1 g IV every 24 h |
| Meropenem | 1 g IV every 8 h | 1 g IV every 12 h | 500 mg IV every 12 h | 500 mg IV every 24 h |
| Levofloxacin | 750 mg IV every 24 h | 750 mg IV every 48 h | 750 mg IV every 48 h | 500 mg loading dose then 250 mg every 48 h |
| Ciprofloxacin | 400 mg IV every 12 h | 400 mg IV every 12 h | 400 mg IV every 24 h | 400 mg IV every 24 h |
| Piperacillin-tazobactam | 4.5 g IV every 8 h | 4.5 g IV every 8 h | 3.375 g IV every 8 h | 2.25 g IV every 8 h |
| Trimethoprim-sulfamethoxazole | 5 mg/kg every 12 h | 5 mg/kg every 12 h | 5 mg/kg every 24 h | Avoid unless directed by microbiology |

## 3. Extended Infusion
Piperacillin-tazobactam, cefepime and meropenem may be given as a 3-hour extended infusion
in critically ill patients. The dosing interval is not further prolonged unless documented
by therapeutic drug monitoring.

## 4. Monitoring
Renal function and clinical response are reviewed at 48 hours. For beta-lactams a loading
dose is never reduced. Trimethoprim-sulfamethoxazole requires potassium and creatinine
monitoring every 48 hours.
"""),

    dict(
        doc_id="SOP-PH-009",
        title="Hyperkalemia Management in Adults",
        effective_date="2024-02-01", published_date="2024-02-01", version="1.0",
        entities=["hyperkalemia", "sodium zirconium cyclosilicate", "calcium gluconate", "insulin"],
        tags=["hyperkalemia", "emergency", "electrolyte"],
        body="""
## 1. Purpose
This SOP defines the immediate management of hyperkalemia in adult inpatients, stratified by
serum potassium and the presence of electrocardiogram (ECG) changes.

## 2. Severity-based Treatment
| Serum potassium | ECG findings | Treatment |
| --- | --- | --- |
| 5.5-5.9 mEq/L | No ECG changes | Stop potassium sources and RAAS inhibitors; repeat potassium in 6 h |
| 6.0-6.4 mEq/L | No ECG changes | Sodium zirconium cyclosilicate 10 g orally three times daily for 48 h plus dietary review |
| 6.0-6.4 mEq/L | ECG changes present | IV calcium gluconate 1000 mg over 10 min, insulin 10 units with 25 g glucose IV, salbutamol 10-20 mg nebulised |
| 6.5 mEq/L or higher | Any ECG | Same as above plus urgent nephrology review and consideration of dialysis |

## 3. Rebound Monitoring
Potassium is rechecked 1 hour after insulin-dextrose therapy and at 4-6 hours for rebound.
Blood glucose is monitored hourly for 6 hours after insulin administration.

## 4. Dialysis and Refractory Hyperkalemia
Patients with CrCl below 15 mL/min and potassium 6.5 mEq/L or higher who fail medical therapy
require urgent haemodialysis. Sodium zirconium cyclosilicate is not a substitute for dialysis
in life-threatening hyperkalemia.
"""),

    dict(
        doc_id="SOP-PH-010",
        title="Contrast-Induced Nephropathy Prevention",
        effective_date="2023-03-01", published_date="2023-03-01", version="1.2",
        entities=["metformin", "iodinated contrast", "sodium bicarbonate"],
        tags=["contrast", "aki", "prevention", "renal"],
        body="""
## 1. Purpose
This SOP defines risk assessment and prophylaxis for contrast-induced nephropathy before
iodinated contrast administration.

## 2. Current Instructions
| Parameter | Hospital instruction |
| --- | --- |
| Hold metformin before iodinated contrast | Hold if eGFR below 45 mL/min/1.73 m2 |
| Restart metformin after contrast | Restart 48 h after contrast if renal function is stable |
| Prophylactic IV hydration | 0.9 percent saline if eGFR below 60 mL/min/1.73 m2 |
| Nephrotoxic drugs peri-contrast | Withhold NSAIDs and diuretics for 24 h before and after contrast |
| Contrast volume limit | Less than 3 mL/kg per procedure or 100 mL whichever is lower |

## 3. Hydration Regimen
Administer 0.9 percent sodium chloride at 1 mL/kg/h for 6-12 hours before and 6-12 hours
after contrast, or a rapid protocol of 3 mL/kg over 1 hour before and 1 mL/kg/h for 6 hours
after. Monitor for volume overload in heart failure.

## 4. High-Risk Patients
Patients with eGFR below 30 mL/min/1.73 m2, diabetes mellitus, heart failure or concurrent
nephrotoxins are discussed with nephrology before elective contrast studies.
"""),

    dict(
        doc_id="SOP-PH-011",
        title="Vancomycin AUC-Guided Dosing Protocol",
        effective_date="2023-01-15", published_date="2023-01-15", version="2.0",
        entities=["vancomycin"], tags=["vancomycin", "antibiotic", "tDM", "renal", "dosing"],
        body="""
## 1. Purpose
This protocol governs vancomycin loading, maintenance dosing, therapeutic drug monitoring
and nephrotoxicity surveillance in adults.

## 2. Loading Dose
For seriously ill patients with suspected or confirmed invasive infection, give a loading
dose of 20 mg/kg (maximum 2000 mg) based on actual body weight, infused over 2 hours.

## 3. Maintenance Dosing
| CrCl (mL/min) | Maintenance dose |
| --- | --- |
| 60 or higher | 15 mg/kg IV every 12 h |
| 50-59 | 15 mg/kg IV every 12 h |
| 30-49 | 15 mg/kg IV every 24 h |
| 15-29 | 10 mg/kg IV every 24 h |
| Below 15 | Loading dose, then redose by measured levels |

## 4. Therapeutic Drug Monitoring
The target AUC24 is 400-600 mg.h/L for serious methicillin-resistant Staphylococcus aureus
infections. Trough-only monitoring with a target trough of 15-20 mcg/mL is accepted when
AUC calculation is not available. First levels are drawn before the fourth dose, and serum
creatinine is checked every 48 hours.

## 5. Nephrotoxicity
If serum creatinine rises by 0.3 mg/dL or more within 48 hours, hold vancomycin and notify
the prescriber. Avoid concurrent piperacillin-tazobactam where an alternative exists.
"""),
]
