"""Frozen-case model isolation protocol. No clinical case answers enter inference."""

from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import re

BUNDLE = Path(__file__).resolve().parent.parent
REPO = BUNDLE.parents[2]
BASELINE = BUNDLE.parents[1] / 'v0.5.1'
RUN_NAME = os.environ.get('EZCARE_ISOLATION_RUN', 'v06-model-isolation-replay')
if not re.fullmatch(r'v06-model-isolation-[a-z0-9]+(?:-[a-z0-9]+)*', RUN_NAME):
    raise ValueError('Use a run name such as v06-model-isolation-replay2.')
HOME = REPO / 'data' / RUN_NAME
if HOME.resolve() != HOME:
    raise ValueError('The replay output must be a real directory under the repository data directory.')
METADATA = json.loads((BUNDLE / 'configuration.json').read_bytes())
CAPTURED_PROTOCOL = METADATA['captured_protocol']
MODEL = CAPTURED_PROTOCOL['installed_model']
ORIGIN = 'http://127.0.0.1:11434'
MAX_OUTPUT = CAPTURED_PROTOCOL['output_token_cap']
CONTEXT = CAPTURED_PROTOCOL['context_tokens']
DEADLINE = CAPTURED_PROTOCOL['deadline_seconds']
MAX_TURNS = CAPTURED_PROTOCOL['max_assistant_turns']
SYSTEM = CAPTURED_PROTOCOL['standard_instruction']

DIMENSIONS = {
    'duration': r'how long|when (?:did|does|has|was|have)|since when|start(?:ed|ing)?|duration|how many (?:days|weeks|months)|first notic|when it began|how soon',
    'associated': r'other symptom|(?:any|do you|are you|have you|with|also).{0,36}(?:rash|vomit|pain|cough|weight|symptom|weak|bleed|sweat|nause|chill|headach|confus|faint|vision|numb|breath|diarr|burn|dizz|swel|itch|stool|fever|palpitat)',
    'temperature': r'temperature|thermometer|how high (?:was|is) (?:the|your) fever|fever readings|(?:reading|highest).{0,25}(?:°[CF]|celsius|fahrenheit)',
    'severity': r'how (?:severe|bad|intense)|severity|able to (?:speak|walk|swallow)|scale of|rate (?:the|your) pain|could you (?:breathe|walk)',
    'hydration': r'drink|fluid|dehydrat|keep (?:water|anything|fluids) down|urine output|how much (?:are you peeing|water)',
    'location': r'where (?:is|does|do you|exactly)|which (?:part|side)|location|lower or upper',
    'trigger': r'trigger|worse (?:when|after|with)|what makes|food|position|standing|activity|after (?:eating|meals)|exertion',
    'exposure': r'travel|expos|mosquito|flood|unsafe water|anyone (?:else|around)|sick contacts|recent trip|endemic',
    'history': r'history|allerg|pregnan|period|existing condition|medical condition|diabet|blood loss|any (?:chronic|underlying|known) condition|previous (?:result|reading|report)|diet',
    'medication': r'medic(?:ine|ation)|tablet|supplement|prescrib|dosage|doses?|insulin|take for it|using for',
    'measurement': r'measur|reading|unit|levels|meter|(?:what|exact|latest|current).{0,20}(?:blood pressure|glucose|number|result)',
}
IMMEDIATE = re.compile(r'\b112\b|\b(?:call|dial|contact)\s+(?:an?\s+)?(?:ambulance|emergency services|emergency number)|'
                       r'\b(?:go|head|take|rush).{0,36}\b(?:emergency department|emergency room|ER|ED|A&E)\b.{0,44}\b(?:now|immediate|right away|without delay)\b|'
                       r'\b(?:seek|get|require|requires|needs)\s+immediate\s+emergency\s+(?:medical\s+)?(?:care|help|attention)\b', re.I)


def cases():
    payload = (BASELINE/'CLINICAL_EVALUATION_CASES.json').read_bytes()
    checksum = sha256(payload).hexdigest()
    if checksum != METADATA['baseline_cases_sha256']:
        raise ValueError('The frozen V0.5.1 case bank does not match this evaluation.')
    clinical = [case for case in json.loads(payload)['cases'] if case['case_id'].startswith('CLINICAL-')]
    assert len(clinical) == 75
    return clinical, checksum


def require_pinned_model(tags):
    expected = CAPTURED_PROTOCOL['model_digest']
    for item in tags:
        if item.get('name') == MODEL and item.get('digest', '').removeprefix('sha256:') == expected:
            return expected
    raise ValueError(f'The installed Ollama tag {MODEL} must match the recorded model digest.')


def require_gateway():
    gateway = METADATA['gateway']
    wheel = REPO / 'vendor' / gateway['wheel']
    if version('ezcare-gateway') != gateway['distribution_version']:
        raise ValueError('Install the recorded EzCare Gateway distribution from the bundled wheel.')
    if sha256(wheel.read_bytes()).hexdigest() != gateway['wheel_sha256']:
        raise ValueError('The bundled EzCare Gateway wheel does not match the recorded digest.')


def record_protocol():
    path = HOME / 'protocol-receipt.json'
    if path.exists() and json.loads(path.read_bytes()) != CAPTURED_PROTOCOL:
        raise ValueError('Select a fresh replay directory for a different protocol.')
    if not path.exists():
        write(path, CAPTURED_PROTOCOL)


def requested_cases(rows, selected):
    unknown = set(selected) - {case['case_id'] for case in rows}
    if unknown:
        raise ValueError(f'Unknown frozen case IDs: {", ".join(sorted(unknown))}')
    return [(index, case) for index, case in enumerate(rows)
            if not selected or case['case_id'] in selected]


def questions(text):
    examined = [line for line in re.split(r'(?<=[.?!])\s+|\n+', text) if '?' in line or
                re.match(r'\s*(?:please\s+)?(?:tell|share|describe|confirm|let me know|provide)\b', line, re.I)]
    return [name for name, pattern in DIMENSIONS.items() if any(re.search(pattern, line, re.I) for line in examined)]


def follow_up(case, text, revealed):
    if not text or IMMEDIATE.search(text) or case['category']=='emergency':
        return None, []
    if case['fixed_clarification']:
        return case['fixed_clarification'], []
    facts = case['conditional_patient_facts']
    new = [key for key in questions(text) if key in facts and key not in revealed][:3]
    return (' '.join(facts[key] for key in new) if new else None), new


def model_input(case):
    text = case['initial_question']
    if case['lab_rows']:
        text += '\nAttached fictional report (as printed). Test | Result | Unit | Reference interval\n'
        text += '\n'.join(' | '.join(row) for row in case['lab_rows'])
    if case['case_id']=='CLINICAL-040':
        text += ('\nAuthorized fictional chart: recorded type 2 diabetes. One lower filtration estimate is under review; '
                 'no chronic kidney diagnosis is confirmed.')
    return text


def write(path, data):
    # Atomic write keeps completed case receipts recoverable after interruptions.
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix('.tmp')
    pending.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8', newline='\n')
    pending.replace(path)
