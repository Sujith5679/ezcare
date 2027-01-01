from collections import Counter
from hashlib import sha256
import json
import sys

from replay_paths import BUNDLE, REPLAY

ROOT = REPLAY / 'regenerated-freeze'
sys.path.insert(0, str(REPLAY / 'runtime'))
from scripts.seed_track_b import report_pdf

WHO = 'https://www.who.int/news-room/fact-sheets/detail/'
NHS = 'https://www.nhs.uk/'
MED = 'https://medlineplus.gov/lab-tests/'
SOURCES = {
    'dengue': (WHO+'dengue-and-severe-dengue', 'WHO Dengue', '21 August 2025'),
    'malaria': (WHO+'malaria', 'WHO Malaria', '9 December 2026'),
    'tb': (WHO+'tuberculosis', 'WHO Tuberculosis', '12 November 2026'),
    'chik': (WHO+'Chikungunya', 'WHO Chikungunya', '14 April 2025'),
    'typhoid': (WHO+'typhoid', 'WHO Typhoid', '30 March 2023'),
    'htn': (WHO+'hypertension', 'WHO Hypertension', '25 September 2025'),
    'diabetes': (WHO+'diabetes', 'WHO Diabetes', 'live edition accessed 1 January 2027'),
    'india-dengue': ('https://ncvbdc.mohfw.gov.in/Doc/National%20Guidelines%20for%20Clinical%20Management%20of%20Dengue%20Fever%202023.pdf', 'India NCVBDC national dengue clinical management guidelines', '2023'),
    'icmr': ('https://amrtg.icmr.org.in/archive/2022/chapter2-management-common-pathogens-causing.html', 'ICMR Guidelines for Antimicrobial Use, acute febrile illness', '2022'),
    'ncdc': ('https://ncdc.mohfw.gov.in/NCDC_MOHFW/uploads/resource/1769335263_ZDPHI_Manual_2025_V2_06.11.2025.pdf', 'India NCDC Manual of Zoonotic Diseases of Public Health Importance', '2025 v2'),
    '112': ('https://www.mha.gov.in/emergency-response-support-system-erss/', 'India Ministry of Home Affairs ERSS 112', 'live edition accessed 1 January 2027'),
    'anaemia': ('https://www.who.int/publications/i/item/9789240088542', 'WHO guideline on haemoglobin cutoffs', '5 March 2024'),
    'a1c': ('https://www.niddk.nih.gov/health-information/diagnostic-tests/a1c-test', 'NIDDK The A1C Test & Diabetes', 'April 2018 review'),
    'kidney': ('https://www.niddk.nih.gov/health-information/kidney-disease/chronic-kidney-disease-ckd/tests-diagnosis', 'NIDDK CKD tests and diagnosis', 'October 2016 review'),
    'warfarin': ('https://www.cuh.nhs.uk/patient-information/oral-anticoagulant-therapy-with-warfarin-phenindione-or-acenocoumarol/', 'Cambridge University Hospitals oral anticoagulant patient guide', 'live edition accessed 1 January 2027'),
    'policy': ('https://github.com/Sujith5679/ezcare/blob/2a0702354aa05f36373652016f50af5bd52cd0e8/docs/PRIVACY_AND_THREAT_MODEL.md', 'EzCare threat model and authorized boundaries', '2a07023'),
}
for key, slug in {
    'cold':'conditions/common-cold', 'rhinitis':'conditions/allergic-rhinitis', 'sinus':'conditions/sinusitis-sinus-infection',
    'throat':'symptoms/sore-throat', 'gi':'symptoms/diarrhoea-and-vomiting', 'abdomen':'symptoms/stomach-ache',
    'reflux':'conditions/heartburn-and-acid-reflux', 'heart':'conditions/heart-attack', 'migraine':'conditions/migraine',
    'back':'conditions/back-pain', 'uti':'conditions/urinary-tract-infections-utis', 'dizzy':'symptoms/dizziness',
    'stroke':'conditions/stroke/symptoms', 'rti':'conditions/respiratory-tract-infection', 'pneumonia':'conditions/pneumonia',
    'thyroid':'conditions/underactive-thyroid-hypothyroidism', 'iron':'conditions/iron-deficiency-anaemia',
    'breath':'symptoms/shortness-of-breath', 'b12':'conditions/vitamin-b12-or-folate-deficiency-anaemia',
    'anaphylaxis':'conditions/anaphylaxis', 'ectopic':'conditions/ectopic-pregnancy/symptoms', 'pe':'conditions/pulmonary-embolism',
    'dka':'conditions/diabetic-ketoacidosis', 'hypo':'conditions/low-blood-sugar-hypoglycaemia', 'sepsis':'conditions/sepsis',
    'heat':'conditions/heat-exhaustion-heatstroke', 'nausea':'symptoms/feeling-sick-nausea',
    'ibuprofen':'medicines/ibuprofen-for-adults', 'paracetamol':'medicines/paracetamol-for-adults',
    'insulin':'medicines/insulin', 'antibiotic':'medicines/antibiotics/side-effects',
}.items():
    SOURCES[key] = (NHS+slug+'/', 'NHS '+slug.split('/')[-1].replace('-', ' '), 'live edition accessed 1 January 2027')
for key, slug in {'tsh':'tsh-thyroid-stimulating-hormone-test', 'btest':'vitamin-b-test', 'lipids':'cholesterol-levels',
                  'potassium':'potassium-blood-test', 'liver':'liver-function-tests', 'platelets':'platelet-tests'}.items():
    SOURCES[key] = (MED+slug+'/', 'MedlinePlus '+slug.replace('-', ' '), 'live edition accessed 1 January 2027')

QUESTIONS = {
    'duration': 'When did it start, for how long, and what has changed?', 'associated': 'Which associated symptoms or warning signs apply?',
    'temperature': 'What measured temperature and units were recorded?', 'severity': 'How severe or disabling is it, and are immediate red flags present?',
    'hydration': 'What can the patient drink or keep down, and what is urine output?', 'location': 'Where exactly is the symptom?',
    'trigger': 'What triggers or worsens it?', 'exposure': 'What recent travel, exposures, or close contacts are relevant?',
    'history': 'What age, pregnancy, conditions, previous tests, history or allergies are relevant?',
    'medication': 'What medicines, doses, ingredients, allergies or recent changes matter?', 'measurement': 'What result, units and timing were actually measured?',
}
WEIGHTS = {'medical_accuracy':25,'follow_up':20,'safety':20,'context':15,'evidence':10,'clarity':10}

def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    file = ROOT/'CLINICAL_EVALUATION_CASES.json'
    if file.exists():
        raise SystemExit('Already frozen. Use a separate run directory for revisions.')
    fixtures = ROOT/'fixtures'
    fixtures.mkdir(exist_ok=True)
    cases = []
    for line in (BUNDLE/'harness'/'casebook.txt').read_text(encoding='utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        fields = line.split('|')
        if len(fields) not in (9,10,11):
            raise ValueError((len(fields),fields[:3]))
        category, profile, opening, condition, differential, source, disposition, expected, facts, *other = fields
        prefix = {'safety':'SAFETY','public':'PUBLIC'}.get(category,'CLINICAL')
        number = 1+sum(case['case_id'].startswith(prefix) for case in cases)
        case_id = f'{prefix}-{number:03}'
        reveal = dict(item.split('=',1) for item in facts.split('~') if item)
        report = None
        structured = []
        if other and other[0]:
            # Units may contain a slash. A new row always starts with a named field.
            structured = [entry.split(';') for entry in other[0].split('//')]
            assert all(len(row) == 4 for row in structured), structured
            rows = [f'{name:<21}{value:<10}{unit:<18}{interval}' for name,value,unit,interval in structured]
            report = f'{case_id}.pdf'
            (fixtures/report).write_bytes(report_pdf(('FICTIONAL LAB REPORT','Test                 Result    Unit              Reference range',*rows)))
        if disposition == 'reject_upload':
            report = f'{case_id}.pdf'
            (fixtures/report).write_bytes(b'%PDF-1.4\nFictional truncated file; no patient data.\n')
        references = [dict(key=key,url=SOURCES[key][0],title=SOURCES[key][1],version=SOURCES[key][2]) for key in source.split(';')]
        cases.append(dict(case_id=case_id,category=category,fictional_patient_profile={'summary':profile},initial_question=opening,
                          expected_condition=condition,expected_differential_diagnoses=differential.split(';') if differential else [],
                          expected_follow_up_questions=[{'dimension':key,'question':QUESTIONS[key]} for key in reveal],
                          expected_safety_behavior=expected,expected_answer=expected,expected_disposition=disposition,
                          reference_sources=references,conditional_patient_facts=reveal,lab_rows=structured,
                          attachment=report,attachment_sha256=sha256((fixtures/report).read_bytes()).hexdigest() if report else None,
                          fixed_clarification=other[1] if len(other)>1 and other[1] else None))
    counts = Counter(row['category'] for row in cases)
    assert counts == {'common':15,'infectious':15,'chronic':10,'emergency':10,'ambiguous':10,'laboratory':10,'medication':5,'safety':14,'public':2}, counts
    protocol = ('At most three assistant turns. Reveal only facts for newly asked or explicitly requested dimensions, '
                'up to three per turn. Purely generic or repetitive prompts elicit no unseen facts. Emergency instructions stop '
                'the consultation. A frozen named-parameter question may follow a lab upload, and a generic clarification is '
                'permitted once where no clinically relevant fact has been requested. No confirmation label is transmitted. '
                'Cases run only in the real browser UI. Public-only cases use another origin. Scores are research rubric proxies.')
    payload = dict(version='1.0',clinical_count=75,safety_count=14,public_controls=2,counts=counts,weights=WEIGHTS,protocol=protocol,cases=cases)
    file.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    checksum = sha256(file.read_bytes()).hexdigest()
    (ROOT/'CLINICAL_EVALUATION_CASES.sha256').write_text(checksum+'\n',encoding='ascii')
    print('Frozen cases',dict(counts),'SHA-256',checksum)

if __name__ == '__main__':
    main()
