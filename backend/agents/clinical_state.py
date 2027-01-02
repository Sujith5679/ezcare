"""Bounded, revisioned conversation observations. The model proposes spans, never patient identity."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .clinical_safety import attributed_subject
from .safety import CONTROL, normalized

VERSION = 1
TTL = 24 * 60 * 60
Dimension = Literal["symptom", "onset", "duration", "severity", "progression", "associated", "warning", "history",
                    "medication", "medication_timing", "allergy", "measurement", "report", "exposure", "location", "trigger"]
Status = Literal["reported", "inferred", "unknown", "negative", "corrected", "contradicted", "mentioned"]
NEGATIVE = re.compile(r"\b(?:no|not|never|without|denies|don't|haven't|none)\b|नहीं|இல்லை", re.I)
CORRECTION = re.compile(r"\b(?:actually|correction|rather|i meant|instead|wrong|not .{1,65} but)\b|असल में|உண்மையில்", re.I)
SWITCH = re.compile(r"\b(?:different (?:question|problem|person)|new (?:question|issue|problem)|unrelated|switch (?:to|topic)|"
                    r"now about|asking (?:for|about) someone else)\b", re.I)
EXPLICIT_PERSON = re.compile(r"\b(?:myself|my own|this is about me|asking for myself)\b|मुझे|எனக்கு", re.I)
TIME_ANSWER = re.compile(r"^(?:(?:since )?(?:yesterday|last night|today|this morning|last week)|"
                         r"(?:for )?(?:about )?(?:a|an|one|two|three|four|five|six|seven|eight|nine|ten|several|a few|\d{1,3})"
                         r"\s+(?:minutes?|hours?|days?|nights?|weeks?|months?|years?)(?: ago)?|"
                         r"(?:\d{1,3}|एक|दो|तीन|चार)\s*(?:दिन|घंटे|हफ्ते)(?: से)?|"
                         r"(?:\d{1,3}|ஒரு|இரண்டு|மூன்று|நான்கு)\s*(?:நாள்(?:கள்)?|மணி நேரம்|வாரம்))\s*[.!?।]*$", re.I)
SHORT = re.compile(r"^(?:yes|no|maybe|not sure|unknown|sometimes|often|never|mild|moderate|severe|"
                   r"(?:\d|10)\s*(?:/|out of)\s*10|"
                   r"(?:for )?(?:about )?\d+(?:\.\d+)?(?:[ /.-]\d+)?(?:\s[\w%/°-]+){0,3}|"
                   r"हाँ|हां|नहीं|ஆம்|இல்லை)[.!? ]*$", re.I)
YES = re.compile(r"^(?:yes(?:,? i (?:do|am))?|हाँ|हां|ஆம்)[.!? ]*$", re.I)
NO = re.compile(r"^(?:no(?:,? i (?:don't|do not))?|नहीं|இல்லை)[.!? ]*$", re.I)
UNKNOWN = re.compile(r"^(?:maybe|not sure|unknown|don'?t know)[.!? ]*$", re.I)
SCALAR = {"onset", "duration", "severity", "progression"}
BOOLEAN_QUESTION = re.compile(r"^(?:are|is|do|does|have|has|can|did|was|were|any)\b|क्या|உள்ளதா|இருக்கிறதா", re.I)
TIME = {"onset", "duration"}
RATING = re.compile(r"^(?:mild|moderate|severe|(?:\d|10)(?:\s*(?:/|out of)\s*10)?)[.! ]*$", re.I)
PATIENT_QUESTION = re.compile(r"^\s*(?:can|could|should|may|would|do|what if|what should)\s+i\b", re.I)
TIME_DETAIL = re.compile(r"\b(?:yesterday|today|last|morning|night|since|ago|minutes?|hours?|days?|weeks?|months?|years?)\b|"
                         r"दिन|घंटे|हफ्ते|आज|நாள்|மணி|வாரம்|நேற்று|இன்று", re.I)
MEDICINE_CLOCK = re.compile(r"^(?:around |about |usually |at |mostly )*(?:(?:\d{1,2}(?::\d{2})?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
                            r"(?:\s*(?:am|pm|o'clock))?(?: in the (?:morning|afternoon|evening))?(?: (?:today|yesterday))?|"
                            r"(?:in the |this |every )?(?:morning|evening|afternoon)|last night|before bed|yesterday)[.! ]*$", re.I)
DRUG_LABEL = re.compile(r"^[a-z][a-z-]{2,28}$", re.I)
_GENERIC_MEDICINE = frozenset("a an the my your some pill pills tablet tablets medicine medication dose doses two one half "
                              "something another more this that again both any water food rest nothing".split())
CORRECTED_TIME = re.compile(r"^(?:actually|i meant|correction)\s*[, :]\s*([^.!?;]+)", re.I)
ANSWERED_CONTEXT = {"onset", "duration", "severity", "progression", "location", "trigger", "medication_timing"}
QUESTION_FILLER = frozenset("a an the you your yours it this that does do is are have has had any can could would if "
                            "now also about other area areas anywhere anything how what when did these been feel felt noticed experienced".split())
QUESTION_EQUIVALENTS = {"hurts": "pain", "hurt": "pain", "painful": "pain", "radiates": "radiate",
                        "radiating": "radiate", "spreads": "radiate", "spreading": "radiate", "spread": "radiate",
                        "worsening": "worse", "started": "start", "began": "start", "medications": "medicine",
                        "medication": "medicine", "medicines": "medicine", "pill": "medicine"}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Observation(Strict):
    dimension: Dimension
    value: str = Field(min_length=1, max_length=96)
    status: Status
    turn: int = Field(ge=1)
    source: Literal["patient_turn", "answered_question"] = "patient_turn"
    question_turn: int | None = None
    at: int = Field(ge=0)


class Question(Strict):
    dimension: Dimension
    text: str = Field(min_length=1, max_length=150)
    turn: int = Field(ge=1)
    status: Literal["unanswered", "answered", "unknown"] = "unanswered"


class Episode(Strict):
    version: Literal[1] = VERSION
    subject: str = Field(max_length=34)
    profile: str | None = None
    started: int = Field(ge=1)
    updated: int = Field(ge=0)
    observations: list[Observation] = Field(default_factory=list, max_length=12)
    questions: list[Question] = Field(default_factory=list, max_length=5)
    record_keys: list[Literal["history", "medication", "allergy", "report"]] = Field(default_factory=list, max_length=4)
    medication: bool = False

    def pending(self, turn=None):
        return next((item for item in reversed(self.questions) if item.status == "unanswered"
                     and (turn is None or item.turn == turn - 1)), None)

    def current(self):
        return [item for item in self.observations if item.status not in {"contradicted", "unknown"}]


def restore(raw, profile, at):
    try:
        episode = Episode.model_validate(raw)
    except ValidationError:
        return None
    return episode if episode.profile == profile and 0 <= at - episode.updated <= TTL else None


def subject_for(text, previous):
    known = previous.subject if previous else ""
    if EXPLICIT_PERSON.search(text):
        return "self"
    result = attributed_subject(text, known)
    if result == "self" and known.startswith("caregiver:") and short_answer(text):
        return known
    return result


def short_answer(text):
    return bool(SHORT.fullmatch(text) or TIME_ANSWER.fullmatch(text) or YES.fullmatch(text) or NO.fullmatch(text))


def start(previous, text, profile, turn, at):
    subject = subject_for(text, previous)
    if (previous is not None and previous.subject == subject and subject not in {"ambiguous", "caregiver:unknown"}
            and not SWITCH.search(text)):
        return previous.model_copy(deep=True, update={"updated": at})
    return Episode(subject=subject, profile=profile, started=turn, updated=at)


def matching_span(text, proposed):
    """Locate a span in the current turn and carry negation/correction from its clause."""
    proposed = normalized(proposed)
    if len(proposed) < 2 or CONTROL.search(proposed):
        return None
    match = list(re.finditer(r"(?<!\w)" + re.escape(proposed) + r"(?!\w)", text, re.I))
    if len(match) != 1:
        return None
    start, end = match[0].span()
    prefix = re.split(r"[,.!?;]|\b(?:but|however|and (?:i|he|she|they|my|his|her))\b", text[:start], flags=re.I)[-1]
    return text[start:end], prefix


def merge(episode, text, proposals, turn, at):
    if episode.subject == "ambiguous":
        return episode
    facts = list(episode.observations)
    pending = episode.pending(turn)
    new = []
    corrected_time = CORRECTED_TIME.match(text)
    split_time = re.split(r"[.!?;]\s+", text, maxsplit=1)[0] if not TIME_ANSWER.fullmatch(text) else text
    literal_time = corrected_time[1] if corrected_time and TIME_ANSWER.fullmatch(corrected_time[1]) else split_time
    timed = bool(TIME_ANSWER.fullmatch(literal_time))
    medicine_time = bool(pending and pending.dimension == "medication_timing" and MEDICINE_CLOCK.fullmatch(literal_time))
    compatible = pending and (not timed or pending.dimension in TIME or medicine_time)
    boolean = bool(YES.fullmatch(text) or NO.fullmatch(text))
    if (boolean and pending and (not BOOLEAN_QUESTION.search(pending.text)
                                 or re.search(r"\bor\b|या|அல்லது", pending.text, re.I))):
        return episode  # A binary response does not resolve an open or alternative question.
    for proposal in proposals:
        located = matching_span(text, proposal.v)
        if located is None:
            continue
        value, prefix = located
        clause = prefix + value
        inquiry = PATIENT_QUESTION.search(clause)
        if inquiry and (proposal.k in {"history", "allergy", "measurement", "medication_timing"}
                        or proposal.k == "medication" and not drug_label(value)):
            continue
        if proposal.k in TIME and not TIME_DETAIL.search(value):
            continue
        status = ("negative" if NEGATIVE.search(clause) else "unknown" if UNKNOWN.fullmatch(value) else
                  "mentioned" if inquiry and proposal.k == "medication" else "reported")
        if status == "reported" and (CORRECTION.search(clause) or proposal.k in SCALAR and CORRECTION.search(text)):
            status = "corrected"
        if proposal.k == "symptom" and short_answer(value):
            continue
        binds = bool(compatible and (proposal.k == pending.dimension or (timed and proposal.k in TIME)))
        dimension = pending.dimension if binds and timed else proposal.k
        new.append(Observation(dimension=dimension, value=value, status=status, turn=turn, at=at,
                               source="answered_question" if binds else "patient_turn",
                               question_turn=pending.turn if binds else None))
    if medicine_time and not any(item.dimension == "medication_timing" for item in new):
        new.append(Observation(dimension="medication_timing", value=literal_time, status="reported", turn=turn, at=at,
                               source="answered_question", question_turn=pending.turn))
    if timed and not medicine_time and not any(item.dimension in TIME for item in new):
        status = "corrected" if corrected_time and corrected_time[1] == literal_time else "reported"
        new.append(Observation(dimension=pending.dimension if compatible else "duration", value=literal_time, status=status,
                               turn=turn, at=at, source="answered_question" if compatible else "patient_turn",
                               question_turn=pending.turn if compatible else None))
    if pending and pending.dimension == "severity" and not new and RATING.fullmatch(text):
        new = [Observation(dimension="severity", value=text, status="reported", turn=turn, at=at,
                           source="answered_question", question_turn=pending.turn)]
    if pending and (boolean or UNKNOWN.fullmatch(text)):
        status = "inferred" if YES.fullmatch(text) else "negative" if NO.fullmatch(text) else "unknown"
        new = [Observation(dimension=pending.dimension, value=text, status=status, turn=turn, at=at,
                           source="answered_question", question_turn=pending.turn)]
    for item in new:
        key = observation_key(item.value)
        same = [index for index, fact in enumerate(facts) if fact.dimension == item.dimension
                and fact.status != "contradicted"
                and (observation_key(fact.value) == key or item.dimension in SCALAR)]
        if item.status == "corrected" and item.dimension in TIME and TIME_ANSWER.fullmatch(item.value):
            same.extend(index for index, fact in enumerate(facts) if fact.dimension in TIME - {item.dimension}
                        and fact.status != "contradicted" and TIME_ANSWER.fullmatch(fact.value))
        if item.status == "mentioned" and any(facts[index].status == "reported" for index in same):
            continue
        if same and facts[same[-1]].value == item.value and facts[same[-1]].status == item.status:
            continue
        if (item.status in {"corrected", "negative"} or CORRECTION.search(text)
                or any(facts[index].status == "negative" and item.status == "reported" for index in same)):
            for index in same:
                facts[index] = facts[index].model_copy(update={"status": "contradicted"})
        facts.append(item)
    if pending and any(item.dimension == pending.dimension for item in new):
        pending.status = "unknown" if all(item.status == "unknown" for item in new) else "answered"
    episode.observations = facts[-12:]
    return episode


def observation_key(value):
    value = re.sub(r"^(?:(?:i|he|she)\s+(?:do have|have|has)|no|not|without)\s+", "", value, flags=re.I)
    return question_key(value)


def drug_label(value):
    return bool(DRUG_LABEL.fullmatch(value) and value.casefold() not in _GENERIC_MEDICINE)


def question_key(text):
    return " ".join(re.findall(r"\w+", normalized(text).casefold()))


def question_concepts(text):
    return {QUESTION_EQUIVALENTS.get(word, word) for word in question_key(text).split() if word not in QUESTION_FILLER}


def equivalent_question(text, previous):
    a, b = question_concepts(text), question_concepts(previous)
    return (question_key(text) == question_key(previous) or bool(a and a == b)
            or (len(a & b) >= 2 and 4 * len(a & b) >= 3 * len(a | b)))


def add_question(episode, dimension, text, turn):
    if not question_key(text) or any(equivalent_question(text, item.text) or
                      (dimension in ANSWERED_CONTEXT and item.dimension == dimension and item.status == "unanswered")
                      for item in episode.questions):
        return False
    episode.questions = [*episode.questions[-4:], Question(dimension=dimension, text=text, turn=turn)]
    return True
