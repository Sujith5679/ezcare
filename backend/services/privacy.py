"""Server-owned request context for outbound calls, independent of redaction."""

from contextvars import ContextVar
import re

from ezcare_gateway.privacy import detect, private_text

outbound = ContextVar("ezcare_outbound_check", default=None)
subject_names = ContextVar("ezcare_inference_subject_names", default=tuple)
encounter = ContextVar("ezcare_encounter_private", default=False)

_CARE = re.compile(
    r"\b(?:pain|pressure|burn(?:s|ing)?|ache\w*|dizz\w*|fatigue|tired|bleed\w*|fever|headach\w*|"
    r"vomit\w*|swell\w*|swollen|breath\w*|cough\w*|confus\w*|faint\w*|palpitation\w*|"
    r"sleep|itch\w*|rash|sugar|glucose|potassium|sweat\w*|allerg\w*|dose\w*|tablet\w*|"
    r"ibuprofen|antibiotic\w*|insulin|medicines?|medications?|pregnan\w*|symptoms?|lab(?:oratory)? result)\b"
    r"|दर्द|बुखार|खांसी|खाँसी|चक्कर|उल्टी|வலி|காய்ச்சல்|மூச்சு|மயக்கம்", re.I,
)
_PERSON = re.compile(
    r"\b(?:i|i'm|i've|me|my|we|our|she|he|his|her|they|their|mum|mom|dad|"
    r"my friend|patient (?:is|has)|for .{0,22} (?:days?|hours?|weeks?)|since|started|"
    r"suddenly|keeps?|right now|when i|should (?:i|we))\b|मुझे|मेरी|मेरे|எனக்கு|என்", re.I,
)
_OPENING = re.compile(r"^(?:(?:sharp|persistent|sudden(?:ly)?|severe|mild|bad|recurring)\s+)?"
                      r"(?:chest (?:pain|pressure)|fever|cough|pain|dizzy|breathless|burning|blood|vomit\w*|"
                      r"headache|night sweats|swollen|sharp|dizzy)\b", re.I)


def personal_clinical_question(text):
    clean = text.replace("’", "'")
    return bool(_CARE.search(clean) and (_PERSON.search(clean) or _OPENING.search(clean)))


def can_send():
    check = outbound.get()
    return not encounter.get() and (check is None or bool(check()))


def sensitive(text):
    return private_text(text) or personal_clinical_question(text) or bool(detect(text, names=subject_names.get()()))
