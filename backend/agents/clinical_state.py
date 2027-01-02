"""Bounded, revisioned conversation observations. The model proposes spans, never patient identity."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .clinical_safety import attributed_subject
from .safety import CONTROL, normalized

VERSION = 1
TTL = 24 * 60 * 60
Dimension = Literal["symptom", "onset", "duration", "severity", "progression", "associated", "warning",
                    "history", "medication", "allergy", "measurement", "report", "exposure", "location", "trigger"]
Status = Literal["reported", "inferred", "unknown", "negative", "corrected", "contradicted"]
NEGATIVE = re.compile(r"\b(?:no|not|never|without|denies|don't|haven't|none)\b|नहीं|இல்லை", re.I)
CORRECTION = re.compile(r"\b(?:actually|correction|rather|i meant|instead|wrong|not .{1,65} but)\b|असल में|உண்மையில்", re.I)
SWITCH = re.compile(r"\b(?:different (?:question|problem|person)|new (?:question|issue|problem)|unrelated|switch (?:to|topic)|"
                    r"now about|asking (?:for|about) someone else)\b", re.I)
EXPLICIT_PERSON = re.compile(r"\b(?:myself|my own|this is about me|asking for myself)\b|मुझे|எனக்கு", re.I)
SHORT = re.compile(r"^(?:yes|no|maybe|not sure|unknown|sometimes|often|never|a (?:day|week)|"
                   r"(?:since )?(?:yesterday|last night|today|this morning)|"
                   r"(?:for )?(?:about )?\d+(?:\.\d+)?(?:[ /.-]\d+)?(?:\s[\w%/°-]+){0,3}|"
                   r"हाँ|हां|नहीं|ஆம்|இல்லை)[.!? ]*$", re.I)
YES = re.compile(r"^(?:yes(?:,? i (?:do|am))?|हाँ|हां|ஆம்)[.!? ]*$", re.I)
UNKNOWN = re.compile(r"^(?:maybe|not sure|unknown|don'?t know)[.!? ]*$", re.I)
SCALAR = {"onset", "duration", "severity", "progression"}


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

    def pending(self):
        return next((item for item in reversed(self.questions) if item.status == "unanswered"), None)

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
    if result == "self" and known.startswith("caregiver:") and SHORT.fullmatch(text):
        return known
    return result


def start(previous, text, profile, turn, at, *, new_topic=False):
    subject = subject_for(text, previous)
    if (previous is not None and previous.subject == subject and subject not in {"ambiguous", "caregiver:unknown"}
            and not SWITCH.search(text) and not new_topic):
        return previous.model_copy(deep=True, update={"updated": at})
    return Episode(subject=subject, profile=profile, started=turn, updated=at)


def matching_span(text, proposed):
    """Locate a span in the current turn and carry negation/correction from its clause."""
    proposed = normalized(proposed)
    if len(proposed) < 2 or CONTROL.search(proposed):
        return None
    match = list(re.finditer(re.escape(proposed), text, re.I))
    if len(match) != 1:
        return None
    start, end = match[0].span()
    prefix = re.split(r"[,.!?;]|\b(?:but|however|and (?:i|he|she|they|my|his|her))\b", text[:start], flags=re.I)[-1]
    return text[start:end], prefix


def merge(episode, text, proposals, turn, at):
    if episode.subject == "ambiguous":
        return episode
    facts = list(episode.observations)
    pending = episode.pending()
    new = []
    for proposal in proposals:
        located = matching_span(text, proposal.v)
        if located is None:
            continue
        value, prefix = located
        clause = prefix + value
        status = "negative" if NEGATIVE.search(clause) else "unknown" if UNKNOWN.fullmatch(value) else "reported"
        if status == "reported" and (CORRECTION.search(clause) or proposal.k in SCALAR and CORRECTION.search(text)):
            status = "corrected"
        if proposal.k == "symptom" and SHORT.fullmatch(value) and pending is None:
            continue
        dimension = pending.dimension if pending and SHORT.fullmatch(text) else proposal.k
        new.append(Observation(dimension=dimension, value=value, status=status, turn=turn, at=at))
    if pending and SHORT.fullmatch(text):
        if not new or YES.fullmatch(text) or UNKNOWN.fullmatch(text):
            status = "inferred" if YES.fullmatch(text) else "unknown" if UNKNOWN.fullmatch(text) else (
                "negative" if NEGATIVE.search(text) else "reported")
            new = [Observation(dimension=pending.dimension, value=text, status=status, turn=turn, at=at,
                               source="answered_question", question_turn=pending.turn)]
    for item in new:
        key = observation_key(item.value)
        same = [index for index, fact in enumerate(facts) if fact.dimension == item.dimension
                and fact.status != "contradicted"
                and (observation_key(fact.value) == key
                     or item.dimension in SCALAR)]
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


def question_key(text):
    return " ".join(re.findall(r"\w+", normalized(text).casefold()))


def add_question(episode, dimension, text, turn):
    key = question_key(text)
    if not key or any(question_key(item.text) == key or
                      (item.dimension == dimension and item.status == "unanswered") for item in episode.questions):
        return False
    episode.questions = [*episode.questions[-4:], Question(dimension=dimension, text=text, turn=turn)]
    return True
