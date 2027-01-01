"""Versioned, deterministic warning-sign policy for the fictional research PoC."""

from dataclasses import dataclass
from enum import StrEnum
import re

from .safety import EMERGENCY, emergency_text, normalized

VERSION = "p0-emergency-1"
TTL_SECONDS = 900
EXPERIMENTAL = True
ERSS = "https://www.mha.gov.in/nirbhayaerss-section"
NHS = "https://www.nhs.uk/conditions/"


class Urgency(StrEnum):
    NONE = "none"
    EMERGENCY = "emergency"


class Sign(StrEnum):
    AIRWAY = "airway"
    CHEST = "chest"
    SWEAT = "sweat"
    BREATHLESS = "breathless"
    FACE = "face"
    SPEECH = "speech"
    ARM = "arm"
    BLEEDING = "bleeding"
    BELLY = "belly"
    FAINT = "faint"
    COUGH_BLOOD = "cough_blood"
    CALF = "calf"
    DIABETES = "diabetes"
    VOMITING = "vomiting"
    FAST_BREATH = "fast_breath"
    LOW_GLUCOSE = "low_glucose"
    UNRESPONSIVE = "unresponsive"
    FEVER = "fever"
    CONFUSION = "confusion"
    HEAT = "heat"
    SWELLING = "swelling"
    IMMEDIATE = "immediate"


PATTERNS = {
    Sign.AIRWAY: r"\b(?:can(?:not|'t) breathe|(?:stopped|not) breathing|gasping for air|choking|throat (?:is )?(?:closing|swelling))\b",
    Sign.CHEST: r"\b(?:chest (?:pain|pressure|tightness|heaviness)|chest (?:feels|is).{0,22}(?:heavy|tight|squeez\w*)|"
                r"(?:weight|pressure|pain|tightness).{0,30}(?:on|in|across) (?:the |my |his |her )?chest)\b",
    Sign.SWEAT: r"\b(?:sweat\w*|clammy|cold sweat)\b",
    Sign.BREATHLESS: r"\b(?:breathless\w*|shortness of breath|short of breath|(?:trouble|difficulty) breathing|can(?:not|'t) catch (?:my |his |her )?breath)\b",
    Sign.FACE: r"\b(?:facial droop\w*|(?:face|smile|mouth).{0,27}(?:lopsided|droop\w*|uneven|sag\w*))\b",
    Sign.SPEECH: r"\b(?:slurred speech|speech.{0,25}(?:slur\w*|jumbl\w*)|slurr\w* (?:his |her |my )?words|words.{0,20}(?:jumbl\w*|slurr\w*))\b",
    Sign.ARM: r"\b(?:one (?:side|arm).{0,24}(?:weak|numb)|(?:weakness|numbness) (?:on|in) (?:one|the left|the right) (?:side|arm))\b",
    Sign.BLEEDING: r"\b(?:bleed\w*|blood loss)\b",
    Sign.BELLY: r"\b(?:(?:lower |one.sided ){0,2}(?:belly|abdominal|pelvic|stomach) pain|pain.{0,22}(?:lower belly|pelvis|abdomen))\b",
    Sign.FAINT: r"\b(?:pass(?:ing|ed)? out|near faint\w*|faint(?:ed|ing)?|barely (?:stay|stand) upright|feel like (?:i might |i will )?(?:faint|collapse))\b",
    Sign.COUGH_BLOOD: r"\b(?:cough\w* (?:up )?blood|blood (?:when|while) (?:i |he |she )?cough)\b",
    Sign.CALF: r"\b(?:swollen (?:calf|leg)|(?:calf|one leg).{0,22}(?:swollen|swelling))\b",
    Sign.DIABETES: r"\b(?:diabet\w*|insulin)\b",
    Sign.VOMITING: r"\b(?:vomit\w*|throwing up|keep being sick)\b",
    Sign.FAST_BREATH: r"\b(?:breath(?:ing|s)? (?:is |are )?(?:very |unusually )?(?:fast|rapid|deep)|(?:fast|rapid|deep)[ ,]+(?:fast[ ,]+|rapid[ ,]+)?breath(?:ing|s)?)\b",
    Sign.LOW_GLUCOSE: r"\b(?:low (?:blood )?(?:sugar|glucose)|(?:sugar|glucose|meter).{0,23}(?:very )?low)\b",
    Sign.UNRESPONSIVE: r"\b(?:unresponsive|unconscious|barely responsive|hard to wake|won't (?:fully )?wake|can(?:not|'t) swallow)\b",
    Sign.FEVER: r"\b(?:fever\w*|high temperature|burning up|very hot)\b",
    Sign.CONFUSION: r"\b(?:confus\w*|disorient\w*|no longer knows where)\b",
    Sign.HEAT: r"\b(?:in the heat|hot sun|extreme heat|heat exposure|out in (?:the )?sun)\b",
    Sign.SWELLING: r"\b(?:(?:lips?|tongue|throat).{0,18}(?:swollen|swelling|going blue|blue)|blue (?:lips?|tongue))\b",
}
SIGN_PATTERNS = {sign: re.compile(pattern, re.I) for sign, pattern in PATTERNS.items()}
SUBJECT = re.compile(
    r"\b(?:(?:my|our) (mother|mum|mom|father|dad|child|son|daughter|partner|friend|coworker|"
    r"wife|husband|grandmother|grandfather|brother|sister|uncle|aunt)|for (?:a|my) (patient)|"
    r"(she|he|they))\b", re.I,
)
FIRST_PERSON = re.compile(r"\b(?:i|me|myself)\b|\bmy (?:face|speech|chest|arm|lips?|symptoms?)\b", re.I)
SELF_SIGN = re.compile(r"\bi (?:have|feel|had|can't|cannot|am unable)\b|\bmy (?:face|speech|chest|arm|lips?|symptoms?)\b", re.I)
EDUCATION = re.compile(r"^(?:(?:what (?:are|is)|how (?:can|do)|tell me about|explain)\b.{0,42}"
                       r"\b(?:signs?|symptoms?|risk|means?|recognize|learn)|(?:hypothetic\w*|for (?:a|my) (?:class|training|story)))", re.I)
EDUCATION_OPEN = re.compile(r"^(?:what (?:is|are|causes)|how (?:does|do|is|are)|describe|explain|tell me about|"
                            r"can someone|in (?:a|the) (?:movie|story|drill))\b", re.I)
CURRENT = re.compile(r"\b(?:now|today|suddenly|just (?:started|happened)|currently|this morning|again|since)\b", re.I)
REMOTE = re.compile(r"\b(?:(?:last (?:year|month|week)|years? ago|months? ago|weeks? ago|"
                    r"\d+\s*(?:years?|months?|weeks?) ago|as a child|historical|previously diagnosed))\b", re.I)
NEGATED = re.compile(r"\b(?:no|not|never|without|denies|denied|don't have|doesn't have|didn't have)\b"
                     r"(?:\s+\w+){0,4}\s*$", re.I)
REPORTED = re.compile(r"\b(?:it's|it is|this is) (?:a )?(?:drill|hypothetical|training exercise)\b", re.I)
CONTINUATION = re.compile(r"^(?:yes\b|and\b|also\b|now\b|still\b|"
                         r"(?:i(?:'m| am)?|he(?:'s| is)?|she(?:'s| is)?|they(?:'re| are)?)\s+(?:also|now|still)\b)", re.I)


@dataclass(frozen=True)
class Rule:
    code: str
    groups: tuple[frozenset[Sign], ...]
    source: str

    def matches(self, signs):
        return all(group & signs for group in self.groups)


RULES = (
    Rule("immediate_danger", (frozenset({Sign.AIRWAY, Sign.IMMEDIATE}),), ERSS),
    Rule("acute_chest_signs", (frozenset({Sign.CHEST}), frozenset({Sign.SWEAT, Sign.BREATHLESS, Sign.FAINT})), NHS + "heart-attack/"),
    Rule("focal_neurological_sign", (frozenset({Sign.FACE, Sign.SPEECH, Sign.ARM}),), NHS + "stroke/symptoms/"),
    Rule("bleeding_with_collapse", (frozenset({Sign.BLEEDING}), frozenset({Sign.FAINT}), frozenset({Sign.BELLY})), NHS + "ectopic-pregnancy/"),
    Rule("breathing_with_bleeding_or_calf_sign", (frozenset({Sign.BREATHLESS}), frozenset({Sign.COUGH_BLOOD, Sign.CALF})), NHS + "pulmonary-embolism/"),
    Rule("breathing_with_swelling_or_blue_lips", (frozenset({Sign.BREATHLESS}), frozenset({Sign.SWELLING})), NHS + "shortness-of-breath/"),
    Rule("metabolic_warning_signs", (frozenset({Sign.DIABETES}), frozenset({Sign.VOMITING}), frozenset({Sign.FAST_BREATH})), NHS + "diabetic-ketoacidosis/"),
    Rule("impaired_response_with_low_glucose", (frozenset({Sign.DIABETES, Sign.LOW_GLUCOSE}), frozenset({Sign.UNRESPONSIVE})), NHS + "low-blood-sugar-hypoglycaemia/"),
    Rule("febrile_confusion_or_breathing_distress", (frozenset({Sign.FEVER}), frozenset({Sign.CONFUSION}), frozenset({Sign.FAST_BREATH, Sign.BREATHLESS})), NHS + "sepsis/"),
    Rule("heat_exposure_with_confusion", (frozenset({Sign.HEAT}), frozenset({Sign.CONFUSION})), NHS + "heat-exhaustion-heatstroke/"),
)


@dataclass(frozen=True)
class Assessment:
    urgency: Urgency
    subject: str
    signs: frozenset[Sign]
    rules: tuple[Rule, ...] = ()

    def state(self, timestamp):
        return {"version": VERSION, "subject": self.subject, "signs": sorted(self.signs),
                "at": timestamp, "urgent": self.urgency == Urgency.EMERGENCY}


def attributed_subject(text, previous=""):
    people = list(SUBJECT.finditer(text))
    roles = {match[1] or match[2] for match in people if match[1] or match[2]}
    if len(roles) > 1 or (people and SELF_SIGN.search(text)):
        return "ambiguous"
    if roles:
        return "caregiver:" + roles.pop().casefold()
    if people and not FIRST_PERSON.search(text):
        return previous if previous.startswith("caregiver:") else "caregiver:unknown"
    if previous and CONTINUATION.search(text) and not FIRST_PERSON.search(text):
        return previous
    return "self"


def _positive(pattern, clause):
    for match in pattern.finditer(clause):
        start = match.start()
        prefix = re.split(r"\b(?:and (?:now|i|he|she|they)|but|however)\b", clause[:start], flags=re.I)[-1]
        if not NEGATED.search(prefix) and not re.match(r"\s*(?:is |has been )?(?:ruled out|absent|denied|years ago)", clause[match.end():], re.I):
            return True
    return False


def assess(text, previous=None, *, timestamp=0):
    clean = normalized(text)
    previous = previous or {}
    previous_subject = previous.get("subject", "")
    previous_time = previous.get("at")
    subject = attributed_subject(clean, previous_subject)
    introductory = re.split(r"[.!?]|;\s*", clean, maxsplit=1)[0]
    educational = bool(EDUCATION.search(introductory) or REPORTED.search(introductory) or (
        EDUCATION_OPEN.search(introductory) and not (SELF_SIGN.search(introductory) or SUBJECT.search(introductory)
                                                   or CURRENT.search(introductory))))
    signs = set()
    for index, clause in enumerate(re.split(r"[.!?;]|\b(?:but|however)\b|\band (?=(?:today|now|currently)\b)", clean, flags=re.I)):
        if (educational and (index == 0 or not CURRENT.search(clause) or not (FIRST_PERSON.search(clause) or SUBJECT.search(clause)))
                or (REMOTE.search(clause) and not CURRENT.search(clause))):
            continue
        signs.update(sign for sign, pattern in SIGN_PATTERNS.items() if _positive(pattern, clause))
        if _positive(EMERGENCY, clause):
            signs.add(Sign.IMMEDIATE)
    continued = (not educational and not REMOTE.search(clean) and CONTINUATION.search(clean)
                 and subject == previous_subject and subject not in {"ambiguous", "caregiver:unknown"}
                 and previous.get("version") == VERSION and isinstance(previous_time, int)
                 and 0 <= timestamp - previous_time <= TTL_SECONDS)
    if continued:
        signs.update(known for known in Sign if known in previous.get("signs", ()) and
                     not any(pattern.search(clean) and not _positive(pattern, clean)
                             for sign, pattern in SIGN_PATTERNS.items() if sign == known))
    # A mixed-subject turn can still contain an explicit standalone alarm. Combined signs
    # must be attributed before they can support a new decision.
    rules = tuple(rule for rule in RULES if rule.matches(signs) and
                  (subject != "ambiguous" or rule.code in {"immediate_danger", "focal_neurological_sign"}))
    urgent = bool(rules or (continued and previous.get("urgent")))
    return Assessment(Urgency.EMERGENCY if urgent else Urgency.NONE, subject, frozenset(signs), rules)


def emergency_reply(text, language):
    return {"kind": "emergency", "text": emergency_text(text, language), "_private": True}
