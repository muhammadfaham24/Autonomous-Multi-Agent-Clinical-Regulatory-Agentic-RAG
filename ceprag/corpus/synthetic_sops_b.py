"""Synthetic hospital SOPs (part B: SOP-PH-012 .. SOP-PH-022)."""

from .synthetic_sops_a import COMMON

SOP_B: list[dict] = [
    dict(
        doc_id="SOP-PH-012",
        title="Gentamicin Extended-Interval Dosing Protocol",
        effective_date="2022-08-08", published_date="2022-08-08", version="1.1",
        entities=["gentamicin"], tags=["gentamicin", "antibiotic", "renal", "dosing"],
        body="""
## 1. Purpose
This protocol defines extended-interval (once-daily) gentamicin dosing in adults, with
renal adjustment and therapeutic drug monitoring.

## 2. Dosing by Renal Function
| CrCl (mL/min) | Dose and interval |
| --- | --- |
| 60 or higher | 5 mg/kg IV every 24 h |
| 50-59 | 5 mg/kg IV every 24 h |
| 30-49 | 5 mg/kg IV every 36 h |
| 15-29 | 5 mg/kg IV every 48 h |
| Below 15 | 5 mg/kg IV once, then redose guided by levels |

Doses are calculated on adjusted body weight in patients with obesity (BMI 30 or higher).
The maximum single dose is 500 mg.

## 3. Therapeutic Drug Monitoring
A random level is drawn 6-14 hours after the first dose and interpreted with the Hartford
nomogram. For extended-interval dosing a 12-hour level below 1 mcg/mL or a trough before the
next dose below 1 mcg/mL is acceptable. A level above 2 mcg/mL at 12 hours requires a
24-hour level and pharmacist review.

## 4. Monitoring for Toxicity
Serum creatinine is checked every 48 hours. Ototoxicity risk is reviewed daily; patients
reporting new tinnitus or hearing loss are assessed by audiology if therapy continues
beyond 72 hours.
"""),

    dict(
        doc_id="SOP-PH-013",
        title="Opioid Prescribing in Renal Impairment",
        effective_date="2023-09-12", published_date="2023-09-12", version="1.0",
        entities=["morphine", "fentanyl", "hydromorphone", "oxycodone", "codeine", "tramadol"],
        tags=["opioid", "analgesia", "renal", "dosing"],
        body="""
## 1. Purpose
This SOP guides opioid selection and dose adjustment in patients with reduced kidney function
to avoid active metabolite accumulation and opioid toxicity.

## 2. Opioid Selection and Adjustment
| Opioid | CrCl 30 or higher | CrCl 15-29 | CrCl below 15 or dialysis |
| --- | --- | --- | --- |
| Fentanyl | No renal adjustment; preferred agent | No renal adjustment; preferred agent | No renal adjustment; preferred agent |
| Morphine | Standard dose, monitor sedation | Reduce dose by 50 percent and monitor closely | Avoid due to metabolite accumulation |
| Hydromorphone | Standard dose | Reduce dose by 50 percent | Reduce dose by 50 percent and monitor closely |
| Oxycodone | Standard dose | Reduce dose by 25-50 percent | Reduce dose by 50 percent |
| Codeine | Standard dose | Avoid | Avoid |
| Tramadol | Standard dose, maximum 400 mg daily | Maximum 200 mg daily | Avoid |

## 3. Extended-Release Formulations
Extended-release morphine and oxycodone are avoided when CrCl is below 30 mL/min. Immediate
release formulations at the lowest effective dose are preferred, with reassessment within
24 hours.

## 4. Monitoring
Sedation score, respiratory rate and pain score are documented every 4 hours for the first
24 hours after initiation or dose change. Naloxone is available at the bedside for patients
on opioids with CrCl below 30 mL/min.
"""),

    dict(
        doc_id="SOP-PH-014",
        title="Gabapentinoid Prescribing in Chronic Kidney Disease",
        effective_date="2022-02-14", published_date="2022-02-14", version="1.0",
        entities=["gabapentin", "pregabalin"], tags=["gabapentinoid", "renal", "dosing", "neuropathy"],
        body="""
## 1. Purpose
This SOP standardises gabapentin and pregabalin dosing in adults with reduced kidney
function, including neuropathic pain, postherpetic neuralgia and epilepsy indications.

## 2. Gabapentin Dosing
| CrCl (mL/min) | Gabapentin total daily dose |
| --- | --- |
| 60 or higher | 300-1200 mg three times daily |
| 30-59 | 300-600 mg once or twice daily |
| 15-29 | 300 mg once daily |
| Below 15 | Avoid |

## 3. Pregabalin Dosing
| CrCl (mL/min) | Pregabalin total daily dose |
| --- | --- |
| 60 or higher | 150-300 mg twice daily |
| 30-59 | 75-150 mg twice daily |
| 15-29 | 25-75 mg once daily |
| Below 15 | 25 mg once daily |

## 4. Titration and Adverse Effects
Start at the lowest dose in the band and titrate slowly over at least 1 week. Monitor for
sedation, dizziness, peripheral edema and falls, particularly in patients older than 65
years. Gabapentinoids are not recommended with concurrent opioids unless the benefit
outweighs the respiratory depression risk.

## 5. Hemodialysis
For patients on hemodialysis, a supplemental dose is given after each dialysis session when
the drug is not entirely removed. Nephrology and pharmacy determine the supplemental dose.
"""),

    dict(
        doc_id="SOP-PH-015",
        title="Digoxin Dosing and Serum Level Monitoring",
        effective_date="2022-06-01", published_date="2022-06-01", version="1.0",
        entities=["digoxin"], tags=["digoxin", "cardiology", "renal", "monitoring"],
        body="""
## 1. Purpose
This SOP guides digoxin loading, maintenance dosing and therapeutic drug monitoring in
adults with reduced kidney function.

## 2. Maintenance Dosing
| CrCl (mL/min) | Digoxin maintenance dose |
| --- | --- |
| 60 or higher | 0.25 mg orally once daily |
| 50-59 | 0.25 mg orally once daily |
| 30-49 | 0.125-0.25 mg orally once daily |
| 15-29 | 0.125 mg orally once daily |
| Below 15 | 0.0625-0.125 mg orally once daily or every other day |

## 3. Loading Dose in Renal Impairment
When rapid digitalisation is required in patients with reduced kidney function, give
0.25 mg IV every 6 hours for 3 doses, then start maintenance dosing.

## 4. Therapeutic Drug Monitoring
The target serum digoxin concentration is 0.5-1.0 ng/mL for heart failure and 0.8-1.2 ng/mL
for atrial fibrillation. Levels are drawn at least 6-8 hours after the last dose and no
earlier than day 7 after initiation or dose change. A level above 1.2 ng/mL requires the
dose to be held and reviewed.

## 5. Toxicity and Interactions
Hypokalemia, hypomagnesemia and hypercalcemia increase digoxin toxicity risk. Amiodarone
reduces digoxin clearance; the digoxin dose is reduced by 50 percent when amiodarone is
started. Verapamil and clarithromycin also raise digoxin levels and require a level check
within 5-7 days.
"""),

    dict(
        doc_id="SOP-PH-016",
        title="Lithium Monitoring and Renal Dose Adjustment",
        effective_date="2023-02-10", published_date="2023-02-10", version="1.0",
        entities=["lithium"], tags=["lithium", "psychiatry", "renal", "monitoring"],
        body="""
## 1. Purpose
This SOP guides lithium dosing, monitoring and renal adjustment in adults with bipolar
disorder or other indications.

## 2. Dose by Renal Function
| CrCl (mL/min) | Lithium carbonate total daily dose |
| --- | --- |
| 60 or higher | 900-1200 mg per day in divided doses |
| 30-59 | 600-900 mg per day in divided doses |
| 15-29 | 300-600 mg per day in divided doses |
| Below 15 | Avoid; psychiatry consult required |

Sustained-release preparations are avoided when CrCl is below 30 mL/min.

## 3. Therapeutic Drug Monitoring
Serum lithium is measured 12 hours after the evening dose. The target trough concentration
is 0.6-1.0 mEq/L for maintenance and 0.8-1.2 mEq/L for acute mania. Levels are checked 5 days
after initiation, then every 3-6 months. TsH and serum creatinine are checked every 6
months, and calcium every 12 months.

## 4. Interacting Medications
Thiazide diuretics, NSAIDs, ACE inhibitors, angiotensin receptor blockers and loop diuretics
reduce lithium clearance. When one is started or stopped, reduce or adjust the lithium dose
by 25-50 percent and check a lithium level within 5-7 days. Metronidazole and
trimethoprim-sulfamethoxazole are avoided.

## 5. Toxicity
A lithium level above 1.2 mEq/L requires holding lithium and a repeat level. Neurological
signs, coarse tremor, vomiting or confusion with a level above 1.5 mEq/L require emergency
assessment and consideration of haemodialysis.
"""),

    dict(
        doc_id="SOP-PH-017",
        title="Colchicine Prescribing and Interaction Management",
        effective_date="2021-05-05", published_date="2021-05-05", version="1.0",
        entities=["colchicine", "clarithromycin", "diltiazem", "verapamil"],
        tags=["colchicine", "gout", "interaction", "renal", "dosing"],
        body="""
## 1. Purpose
This SOP defines colchicine dosing for acute gout flare and prophylaxis, with adjustment for
renal impairment and CYP3A4 or P-glycoprotein interactions.

## 2. Acute Gout Flare
The standard acute regimen is 1.2 mg orally at the first sign of flare followed by 0.6 mg
one hour later. In patients with CrCl below 30 mL/min, avoid colchicine for acute flare.
In patients with mild to moderate hepatic impairment, reduce the dose by 50 percent.

## 3. Dose Adjustment with Interacting Drugs
| Interacting drug | Colchicine recommendation |
| --- | --- |
| Clarithromycin (strong CYP3A4 and P-gp inhibitor) | Reduce colchicine to 0.3 mg once daily |
| Ketoconazole or itraconazole | Reduce colchicine to 0.3 mg once daily |
| Diltiazem or verapamil (moderate CYP3A4 inhibitor) | Acute flare: 0.6 mg then 0.3 mg 1 h later; prophylaxis 0.3 mg twice daily |
| Statins | Monitor for myopathy; consider dose reduction |
| Cyclosporine | Reduce colchicine to 0.3 mg once daily |

## 4. Prophylaxis
Colchicine 0.6 mg once or twice daily for 3-6 months when urate-lowering therapy is started.
In patients with CrCl below 30 mL/min, prophylaxis is limited to 0.3 mg once daily and
duration should not exceed 3 months.

## 5. Safety Monitoring
Monitor for diarrhea, myopathy and cytopenias. Colchicine is avoided in patients with
combined renal and hepatic impairment.
"""),

    dict(
        doc_id="SOP-PH-018",
        title="Allopurinol Initiation and HLA-B*5801 Screening",
        effective_date="2021-10-12", published_date="2021-10-12", version="1.0",
        entities=["allopurinol"], tags=["allopurinol", "gout", "renal", "dosing", "hla"],
        body="""
## 1. Purpose
This SOP governs allopurinol initiation, dose titration, maximum doses in chronic kidney
disease and screening for severe cutaneous adverse reactions.

## 2. Initiation and Dose Limits
Start allopurinol at 300 mg daily for adults with a normal or mildly reduced eGFR. For
patients with chronic kidney disease (stages 3-5), the starting dose is 300 mg daily and the
dose is titrated to urate. The maximum dose in patients with CrCl 30-59 mL/min is 300 mg
per day.

| Parameter | Hospital instruction |
| --- | --- |
| Starting dose in chronic kidney disease | 300 mg daily |
| Maximum dose if CrCl 30-59 mL/min | 300 mg per day |
| Starting dose in heart failure with reduced ejection fraction | 100 mg daily |
| HLA-B*5801 screening | Optional; consider in patients of Han Chinese, Thai or Korean descent |
| Target serum urate | Below 6.5 mg/dL |

## 3. Monitoring
Check serum urate and renal function 2-4 weeks after initiation and after each dose
increase. Discontinue allopurinol immediately if a skin rash, mucosal involvement or
eosinophilia develops.

## 4. Acute Gout Prophylaxis
Colchicine 0.6 mg once daily or an NSAID is used for 3-6 months when allopurinol is started.
Do not stop allopurinol during an acute gout flare.
"""),

    dict(
        doc_id="SOP-PH-019",
        title="Sitagliptin and Incretin Renal Dosing",
        effective_date="2023-07-01", published_date="2023-07-01", version="1.2",
        entities=["sitagliptin"], tags=["sitagliptin", "diabetes", "renal", "dosing"],
        body="""
## 1. Purpose
This SOP defines the renal dose adjustment of sitagliptin, a DPP-4 inhibitor used in type 2
diabetes mellitus.

## 2. Dose by Renal Function
| eGFR (mL/min/1.73 m2) | Sitagliptin dose |
| --- | --- |
| 45 or higher | 100 mg orally once daily |
| 30-44 | 50 mg orally once daily |
| Below 30 | 25 mg orally once daily |
| Hemodialysis or peritoneal dialysis | 25 mg orally once daily after dialysis |

## 3. Combination with Metformin
When sitagliptin is combined with metformin, follow the metformin prescribing SOP-PH-006 for
renal thresholds and hold rules at the time of contrast administration.

## 4. Monitoring and Safety
No routine dose adjustment is required for hepatic impairment. Review renal function at
least every 6 months. Counsel patients on the risk of pancreatitis and severe joint pain.
"""),

    dict(
        doc_id="SOP-PH-020",
        title="NSAID Avoidance and Renal Safety",
        effective_date="2021-08-19", published_date="2021-08-19", version="1.0",
        entities=["ibuprofen", "naproxen", "ketorolac", "diclofenac", "celecoxib", "nsaid"],
        tags=["nsaid", "renal", "aki", "safety"],
        body="""
## 1. Purpose
This SOP limits nonsteroidal anti-inflammatory drug (NSAID) use in patients at risk of acute
kidney injury and defines safer analgesic alternatives.

## 2. Restrictions
| Parameter | Hospital instruction |
| --- | --- |
| eGFR threshold for avoidance | Avoid NSAIDs if eGFR is below 30 mL/min/1.73 m2 |
| Concomitant RAAS blocker and diuretic | Allowed with daily creatinine monitoring |
| Duration in eGFR 45-59 | Up to 14 days at the lowest effective dose |
| Preferred alternative | Paracetamol up to 4 g per day |
| Ketorolac | Avoid in all patients with eGFR below 60 mL/min/1.73 m2 |

## 3. Prescribing Requirements
Document the indication, planned duration and baseline creatinine before starting an NSAID.
Do not prescribe more than one NSAID at a time, including over-the-counter products. Review
creatinine within 72 hours of starting an NSAID in patients older than 65 years.

## 4. Acute Kidney Injury
Stop the NSAID immediately if creatinine rises by 0.3 mg/dL or more within 48 hours or urine
output falls below 0.5 mL/kg/h for 6 hours.
"""),

    dict(
        doc_id="SOP-PH-021",
        title="Pediatric and Geriatric Weight-Based Dosing",
        effective_date="2024-03-01", published_date="2024-03-01", version="1.1",
        entities=["vancomycin", "gentamicin", "enoxaparin", "acetaminophen"],
        tags=["pediatric", "geriatric", "weight-based", "dosing"],
        body="""
## 1. Purpose
This SOP provides weight-based dosing standards for pediatric patients and general dosing
principles for older adults.

## 2. Pediatric Weight-Based Doses
| Drug | Pediatric dose | Maximum single dose |
| --- | --- | --- |
| Vancomycin | 15 mg/kg IV every 6 h | 1000 mg |
| Gentamicin | 7.5 mg/kg IV every 24 h | 300 mg |
| Enoxaparin (treatment) | 1 mg/kg SC every 12 h | 100 mg |
| Enoxaparin (prophylaxis, age 2 months or older) | 0.5 mg/kg SC every 12 h | 40 mg |
| Acetaminophen | 15 mg/kg orally every 6 h | 1000 mg |

Doses are calculated on actual body weight in children. Neonates and infants younger than 3
months require neonatology approval for enoxaparin dosing.

## 3. Geriatric Dosing Principles
For adults aged 65 years or older, start at the lower end of the dosing range and titrate
slowly. Review the Beers criteria at medication reconciliation. Avoid diphenhydramine,
benzodiazepines and long-acting sulfonylureas where safer alternatives exist.

## 4. Renal Function in Older Adults
Serum creatinine may overestimate kidney function in older adults with low muscle mass.
Estimate CrCl with Cockcroft-Gault per SOP-PH-001 and use the lower dosing band when values
are borderline.
"""),

    dict(
        doc_id="SOP-PH-022",
        title="Medication Reconciliation and Renal Dose Alert Escalation",
        effective_date="2024-04-01", published_date="2024-04-01", version="1.0",
        entities=["renal dose alert", "medication reconciliation"],
        tags=["reconciliation", "escalation", "workflow", "governance"],
        body="""
## 1. Purpose
This SOP defines how renal dose alerts generated by the electronic medication record are
triaged, escalated and documented at admission, transfer and discharge.

## 2. Escalation Tiers
| Tier | Trigger | Required action | Timeframe |
| --- | --- | --- | --- |
| Tier 1 | eGFR below 60 and a high-alert drug ordered without renal adjustment | Pharmacist review and prescriber contact | Within 24 h |
| Tier 2 | eGFR below 30 and a high-alert drug newly started | Pharmacist and nephrology review | Within 4 h |
| Tier 3 | Suspected acute kidney injury with creatinine rise of 0.3 mg/dL or more in 48 h | Hold nephrotoxic drugs and notify prescriber | Within 1 h |
| Tier 4 | Potassium 6.5 mEq/L or higher with ECG changes | Activate hyperkalemia pathway SOP-PH-009 | Immediate |

## 3. Closure of Alerts
An alert may be closed only with a documented action: dose adjusted, drug discontinued,
alternative selected, or a clinical override with reason. Alerts may not be dismissed
without a documented reason.

## 4. Audit and Reporting
Pharmacy informatics audits alert closure monthly and reports sustained override rates above
20 percent to the Pharmacy and Therapeutics Committee. All override reasons are coded for
quality improvement review.
"""),
]
