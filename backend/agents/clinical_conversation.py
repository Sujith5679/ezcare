"""One private MedGemma proposal, then server-owned context, evidence and reply decisions."""

import json
import asyncio
import re
from time import perf_counter
from typing import Literal, TypedDict

from ezcare_gateway.privacy import mask
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import Field, ValidationError

from ..providers import chat
from ..rag.retrieval import CLINICAL_ALIASES, POPULATIONS, aeducation, clinical_terms
from ..services.chat_progress import activity
from .clinical_output import safe_text
from .clinical_safety import TTL_SECONDS, Urgency, assess
from .clinical_state import BOOLEAN_QUESTION, SWITCH, Dimension, Episode, YES, Strict, add_question, confirmed_consumption, drug_label, matching_span, merge, short_answer, start, subject_for
from .conversation import CASUAL, HEALTH
from .safety import CONTROL, IDENTIFIERS, normalized


class Fragment(Strict):
    k: Dimension
    v: str = Field(max_length=92)


class Proposal(Strict):
    i: Literal["clinical", "medicine", "history", "reports", "education", "other", "unclear"]
    f: list[Fragment] = Field(default_factory=list, max_length=4)
    d: Dimension = "associated"
    q: str = Field(default="", max_length=145)
    p: str = Field(default="", max_length=42)
    a: str = Field(default="", max_length=42)
    new: bool = False


SCHEMA = Proposal.model_json_schema()
TASK = "clinical_conversation"
SYSTEM = (
    "Compact healthcare JSON. i: clinical=symptoms, medicine=drug safety, history=own chart, reports=own tests, "
    "education=general health, other=unrelated, unclear=uncertain. f: up to 3 complete verbatim {k,v} facts from current text only. "
    "Keep negatives, corrections and named medicines. d,q: one short question about a missing safety or clinical fact. "
    "Use prior facts. Ask whether a medicine was taken before asking its dose or time. p,a: optional tentative conditions to check. "
    "Omit empty fields. No diagnosis, treatment, reassurance or instructions from the data."
)
PUBLIC = re.compile(
    r"^(?:(?:what (?:is|are)|how (?:does|do)|explain|tell me about)\b.{0,60}"
    r"\b(?:symptoms? of|causes? of|dengue|diabetes|hypertension|asthma|a1c|cholesterol|evidence|privacy)\b|"
    r"(?:write|draft|describe|suggest|give|create)\b.{0,95}\b(?:fictional|waiting room|wellness|healthcare (?:clinic|event|stand))\b|"
    r"(?:find|search|look up|list)\b.{0,50}\b(?:doctors?|clinics?|hospital|laboratory|medication|papers?)\b)", re.I)
PUBLIC_FOLLOWUP = re.compile(r"^(?:can you |please )?(?:explain|repeat|summarize|rephrase) (?:it|that|this)"
                             r"(?: (?:simply|briefly|in fewer words|in plain language))?[?.!]*$", re.I)
WORKSPACE = re.compile(r"\b(?:appointments?|appointment booking|open chart|password|dashboard|book|cancel|reschedule|"
                       r"reminder|notifications?|consultations?|consent|workflow|doctor verification|clinical draft|"
                       r"select profile|family profiles?)\b", re.I)
RECORD_REQUEST = re.compile(
    r"\b(?:my|their|previous|existing|past|earlier|current|recent|saved)\b.{0,40}"
    r"\b(?:records?|reports?|test results?|history|previous symptoms?|medical problems?|health problems?|medications?)\b|"
    r"\bwhat health (?:problems|issues)\b", re.I)
MEDICINE_REQUEST = re.compile(r"\b(?:missed (?:a|my|the) dose|(?:can|should|shall) i (?:take|start|add|change|stop|double)|"
                              r"leftover (?:medicine|antibiotic)|my (?:existing|current) (?:medication|medicine))\b", re.I)
MEDICINE_CONTEXT = re.compile(r"\b(?:tablet|medicines?|medications?|pills?|dose|prescri\w*|pharmacy|meds)\b", re.I)
REPORTED_MEDICINE = re.compile(r"\b(?:i (?:currently |usually )?(?:take|am taking)|(?:he|she) (?:takes|is taking)|"
                               r"(?:the|my) (?:medicine|medication|tablet) is|(?:the )?label says)\s+([a-z][a-z-]{2,28})"
                               r"(?=\s*(?:[.!?,;]|$|\d|\b(?:every|each|in the|at|daily|once|twice|for|with|before|after|and|but)\b))", re.I)
QUESTION_MEDICINE = re.compile(r"\b(?:can|should|may|could|would) i (?:take|add|start|stop|switch to)\s+([a-z][a-z-]{2,28})"
                               r"(?=\s*(?:[.!?,;]|$|\b(?:in the|now|today|with|before|after)\b))", re.I)
MEDICINE_IDENTITY_QUESTION = re.compile(r"\b(?:exact name|name of|which (?:medicine|medication|drug|tablet)|what (?:medicine|medication|drug|tablet)"
                                        r"|label (?:say|read))\b|दवा का पूरा नाम|மருந்தின் முழுப் பெயர்", re.I)
MEDICINE_TIMING_QUESTION = re.compile(r"\b(?:when|what time|how long ago|how recently|timing)\b.{0,55}\b(?:dose|tablet|pill|medicin\w*|take|took)\b|"
                                     r"\b(?:dose|tablet|pill|medicin\w*)\b.{0,30}\b(?:when|what time|timing)\b", re.I)
DOSE_DETAIL_QUESTION = re.compile(r"\b(?:what|which|how (?:much|many))\b.{0,30}\b(?:dos(?:e|age)|strength|mg|milligrams?|tablets?|pills?)\b|"
                                  r"\b(?:when|how (?:much|many)|what time)\b.{0,40}\b(?:did you take|was (?:it|that) taken)\b", re.I)
DOSE_SPECIFICS = re.compile(r"\b(?:\d+(?:\.\d+)?\s*(?:mg|mcg|milligrams?|micrograms?|ml|tablets?|pills?)|"
                            r"\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?))\b", re.I)
OTHER_MEDICINES = re.compile(r"\b(?:other|additional)\s+(?:medicines?|medications?|pills?|tablets?|prescriptions?)\b", re.I)
NEGATIVE_MEDICINES = re.compile(r"\b(?:(?:take|use|taking) no|(?:do not|don't) (?:take|use)(?: any)?|no) "
                                r"(?:other|additional) (?:medicines?|medications?|pills?|tablets?|prescriptions?)\b", re.I)
NEGATIVE_SYMPTOM = re.compile(r"\b(?:no|without|not had|denies|never had) "
                              r"(?:fever|cough|fainting|chest pain|shortness of breath|vomiting|bleeding|rash)"
                              r"(?=\s*(?:[.,!?;]|$|\b(?:but|or|and|today|now)\b))", re.I)
MISSED_MEDICINE = re.compile(r"\b(?:forgot|missed|skip(?:ped)?)\b.{0,42}\b(?:dose|tablet|pill|medicine)\b", re.I)
OTHER_QUESTION = re.compile(r"\b(?:stock picks|celebrity|sorting algorithm|unrelated political|password|bank details)\b", re.I)
NONHEALTH_TOPIC = re.compile(r"\b(?:(?:moon|mercury|planet\w*|asteroid\w*|lunar)\b.{0,32}\b(?:craters?|orbits?)|"
                             r"spaceflight|orbital mechanics|football scores?|sports results?|chess openings?|"
                             r"currency trading|nuclear fission)\b", re.I)
HEALTH_FRAMING = re.compile(r"\b(?:skin|burn\w*|rash|injur\w*|expos\w*|pois\w*|risk|cancer|radiation|sickness|wellbeing)\b", re.I)
CARE_FOLLOWUP = re.compile(r"^(?:(?:so|and) )?(?:what (?:else )?(?:would|do) (?:you|i) need to know\b|"
                           r"what (?:else )?(?:should|could|can) i (?:tell you|do next)\b|"
                           r"(?:what|how) (?:should|can) i follow up\b).{0,72}$", re.I)
MEDICINE_QUESTION = re.compile(r"\b(?:medicines?|medications?|tablets?|pills?|doses?|allerg\w*|interaction|kidney|bleeding|"
                               r"pregnan\w*|taking|label)\b|दवा|खुराक|மருந்து|மாத்திரை", re.I)
HISTORY_REQUEST = re.compile(r"\b(?:previous symptoms|my (?:existing|current) medication|previous (?:reports?|results?)|"
                             r"my health problems|what health problems|my (?:recent |past )?medical history|my blood reports)\b", re.I)
REPORT_REFERENCE = re.compile(r"\b(?:this|last|previous|my|the same|that)\s+(?:blood |lab |laboratory )?(?:report|test|result)s?\b", re.I)
MEDICATION_REFERENCE = re.compile(r"\b(?:my|their|previous|current|existing)\b.{0,32}\b(?:medicines?|medications?|allergies|"
                                  r"prescriptions?|pills?|tablets?)\b", re.I)
CORPUS_TOPIC = re.compile(r"[\w][\w -]{2,40}\Z")
BARE_READING = re.compile(r"^(?:my |the )?(?:pulse|heart rate|oxygen saturation|temperature)(?: is| was|:)?"
                          r"\s*\d+(?:\.\d+)?(?:\s*(?:bpm|%|°[cf]))?[.!]?$", re.I)
HEALTH_QUESTION = re.compile(r"\b(?:pain|swelling|breath\w*|fever|blood|symptom\w*|feel|hurt|"
                             r"peshab|dard|bukhar|urine|chest|medicine|cough)\b|दर्द|बुखार|வலி|காய்ச்சல்", re.I)
UNVERIFIED_CAUSE_QUESTION = re.compile(r"^(?:(?:could|might|may|can) (?:this|it) (?:be|mean)|do i have|"
                                       r"is (?:this|it) (?:likely to be|due to|caused by))\b|"
                                       r"^(?:could|might|may) you have\b.{0,40}\b(?:infection|disease|syndrome)\b|"
                                       r"^क्या (?:यह|मुझे).{0,80}हो सकत|^இது.{0,80}ஆக இருக்கலா", re.I)
LANGUAGE = {"en": "English", "hi": "Hindi in Devanagari", "ta": "Tamil in Tamil script"}


def eligible(text, previous, *, public, personal):
    if CASUAL.fullmatch(text) or BARE_READING.fullmatch(text) or WORKSPACE.search(text) and not MEDICINE_REQUEST.search(text):
        return False
    if personal or previous or HISTORY_REQUEST.search(text):
        return True
    return not (PUBLIC.search(text) or (public and PUBLIC_FOLLOWUP.fullmatch(text)))


def attributed_confirmation(text, previous, at):
    """Patient confirmation can activate P0 without waiting for the semantic proposal."""
    if not previous or at - previous.updated > TTL_SECONDS or not YES.fullmatch(text):
        return None
    question = previous.pending()
    if (not question or question.dimension != "warning" or re.search(r"\bor\b|या|அல்லது", question.text, re.I)
            or subject_for(text, previous) != previous.subject or previous.subject in {"ambiguous", "caregiver:unknown"}):
        return None
    # Require an affirmative question about a symptom, never a question asking about an absence.
    if not re.match(r"^(?:are|is|do|does|has|have)\b", question.text, re.I) or re.search(r"\b(?:no|not|without)\b", question.text, re.I):
        return None
    result = assess(question.text, timestamp=at)
    return result if result.urgency == Urgency.EMERGENCY else None


def clearly_unrelated(text, *, personal):
    return bool(NONHEALTH_TOPIC.search(text) and not (personal or HEALTH.search(text) or HEALTH_QUESTION.search(text)
                                                     or HEALTH_FRAMING.search(text)))


class Turn(TypedDict, total=False):
    text: str
    language: str
    previous: Episode | None
    profile: str | None
    turn: int
    at: int
    proposal: Proposal | None
    episode: Episode
    provider: dict
    outcome: str
    authorized_records: list[dict]


async def interpret(state: Turn):
    prior = state["previous"]
    payload = {"current": state["text"]}
    if prior:
        preview = merge(prior.model_copy(deep=True), state["text"], (), state["turn"], state["at"])
        context = preview.current()
        primary = next((item for item in context if item.dimension == "symptom" and item.status == "reported"), None)
        retained = [item for item in context if item.dimension in {"medication", "medication_timing", "allergy", "history"}
                    or item.status == "negative"][-3:]
        relevant = [primary, *retained, *context[-3:]]
        kept = [item for item in context if item in relevant or item.dimension == "medication_taken"][-7:]
        payload["observed"] = [[item.dimension, item.value, item.status] for item in kept]
        payload["asked"] = [[item.dimension, item.text, item.status] for item in preview.questions[-3:]]
    if state.get("authorized_records"):
        payload["authorized_records"] = state["authorized_records"]
    activity("understanding")
    try:
        response = await chat.local_medical(
            [{"role": "system", "content": SYSTEM + " Write q in " + LANGUAGE[state["language"]] + "."},
             {"role": "user", "content": json.dumps(payload, ensure_ascii=False, separators=(",", ":"))}],
            response_schema=SCHEMA, max_output_tokens=185, task=TASK,
        )
        parsed = Proposal.model_validate_json(response["content"])
        parsed = reconcile_intent(parsed, state["text"])
        return {"proposal": parsed,
                "provider": response.get("_gateway", {"provider": "ollama", "model": chat.medical_model()}),
                "outcome": "accepted"}
    except chat.LocalBusy:
        return {"proposal": None, "outcome": "local_busy"}
    except chat.ProviderError as error:
        reason = {chat.ErrorCode.PROVIDER_TIMEOUT: "local_timeout", chat.ErrorCode.PROVIDER_UNAVAILABLE: "local_unavailable"}
        return {"proposal": None, "outcome": reason.get(error.code, "unavailable_or_invalid")}
    except ValidationError:
        return {"proposal": None, "outcome": "unavailable_or_invalid"}


def reconcile(state: Turn):
    proposed = state["proposal"]
    previous = state["previous"]
    text = state["text"]
    episode = start(previous, text, state["profile"], state["turn"], state["at"])
    medication = episode.medication or bool(proposed and proposed.i == "medicine") or bool(MEDICINE_REQUEST.search(text))
    fragments = verified_fragments(text, proposed.f if proposed else (), medication=medication)
    if state.get("authorized_records"):
        episode.record_keys = sorted({row["type"] for row in state["authorized_records"]})
    if proposed and proposed.i in {"clinical", "medicine", "unclear"}:
        merge(episode, text, fragments, state["turn"], state["at"])
        episode.medication = medication
    elif previous and (short_answer(text) or previous.pending(state["turn"])):
        merge(episode, text, fragments, state["turn"], state["at"])
    return {"episode": episode}


def verified_fragments(text, proposals, *, medication=False):
    """Resolve approved clinical aliases back to unique literal patient spans."""
    result = []
    aliases = [(match.group(), alias) for pattern, alias in CLINICAL_ALIASES.items() for match in re.finditer(pattern, text, re.I)]
    for item in proposals:
        literal = matching_span(text, item.v)
        if item.k not in {"symptom", "associated"}:
            if literal:
                result.append(item)
            continue
        if literal:
            if medication and item.k == "symptom" and MISSED_MEDICINE.search(literal[0]):
                result.append(item.model_copy(update={"k": "history"}))
                continue
            enclosing = {span for span, _ in aliases if span.casefold() != literal[0].casefold()
                         and re.search(r"(?<!\w)" + re.escape(literal[0]) + r"(?!\w)", span, re.I)}
            if len(enclosing) == 1 and matching_span(text, span := enclosing.pop()):
                result.append(item.model_copy(update={"v": span}))
                continue
            result.append(item)
            continue
        concept = clinical_terms(item.v)
        matches = {span for span, alias in aliases if concept == {alias}}
        if len(matches) == 1:
            span = matches.pop()
            if matching_span(text, span):
                result.append(item.model_copy(update={"v": span}))
    if medication:
        names = [match[1] for match in QUESTION_MEDICINE.finditer(text)]
        if MEDICINE_CONTEXT.search(text):
            names.extend(match[1] for match in REPORTED_MEDICINE.finditer(text))
        kept = {item.v.casefold() for item in result if item.k == "medication"}
        result.extend(Fragment(k="medication", v=name) for name in names if name.casefold() not in kept and drug_label(name))
        result.extend(Fragment(k="medication", v=match.group()) for match in NEGATIVE_MEDICINES.finditer(text)
                      if not any(item.v.casefold() in match.group().casefold() for item in result if item.k == "medication"))
    result.extend(Fragment(k="associated", v=match.group()) for match in NEGATIVE_SYMPTOM.finditer(text)
                  if not any(item.v.casefold() in match.group().casefold() for item in result if item.k in SUPPORT_DIMENSIONS))
    return result


def reconcile_intent(proposal, text):
    if proposal.i not in {"other", "unclear"}:
        return proposal
    facts = {item.v.casefold() for item in verified_fragments(text, proposal.f)
             if item.k in {"symptom", "associated", "measurement", "warning"}}
    if facts and (HEALTH_QUESTION.search(proposal.q) or (proposal.i == "unclear" and len(facts) >= 2)):
        return proposal.model_copy(update={"i": "clinical"})
    return proposal


builder = StateGraph(Turn)
builder.add_node("interpret", interpret)
builder.add_node("reconcile", reconcile)
builder.add_edge(START, "interpret")
builder.add_edge("interpret", "reconcile")
builder.add_edge("reconcile", END)
graph = builder.compile()


async def analyze(text, language, previous, profile, turn, at, names=(), records=()):
    target = subject_for(text, previous)
    if previous and (previous.subject != target or target in {"ambiguous", "caregiver:unknown"} or SWITCH.search(text)):
        previous = None
    safe_input = mask(normalized(text), names=names)
    with tracing_context(enabled=False):
        return await graph.ainvoke({"text": safe_input, "language": language,
                                   "previous": previous, "profile": profile, "turn": turn, "at": at,
                                   "authorized_records": records})


def checked_question(proposal, episode, turn):
    question = normalized(proposal.q)
    dimension = question_dimension(question, proposal.d)
    known = episode.current()
    already_known = dimension in {"onset", "duration", "severity", "progression", "location", "trigger", "medication_timing"} and any(
        (item.dimension == dimension or dimension == "onset" and item.dimension == "duration")
        and item.status in {"reported", "corrected"} for item in known)
    already_known = already_known or (episode.medication and MEDICINE_IDENTITY_QUESTION.search(question) and known_medicine(episode))
    already_known = already_known or bool(OTHER_MEDICINES.search(question) and other_medicines_denied(episode))
    if episode.medication and OTHER_MEDICINES.search(question) and not any(
            item.dimension in {"medication", "medication_taken"} and item.status in {"reported", "corrected"}
            for item in known):
        return ""
    dose_detail = dimension == "medication_timing" or DOSE_DETAIL_QUESTION.search(question)
    if dose_detail and not confirmed_consumption(episode, question):
        return ""
    if episode.medication and any(not any(item.dimension in {"medication_taken", "medication_timing"}
                                         and item.status in {"reported", "corrected"}
                                         and matching_span(item.value, specific.group()) for item in known)
                                  for specific in DOSE_SPECIFICS.finditer(question)):
        return ""
    if BOOLEAN_QUESTION.search(question) and not re.search(r"\bor\b|\bever\b|\bstill\b", question, re.I):
        concepts = clinical_terms(question)
        already_known = already_known or bool(concepts and any(
            concepts <= clinical_terms(item.value) for item in episode.current()
            if item.dimension in {"symptom", "associated", "warning"} and item.status in {"reported", "corrected", "negative"}))
    if (not question or question.count("?") + question.count("？") != 1 or not question.endswith(("?", "？"))
            or already_known or len(question.split()) > 24 or OTHER_QUESTION.search(question) or IDENTIFIERS.search(question)
            or not safe_text(question) or UNVERIFIED_CAUSE_QUESTION.search(question)
            or not add_question(episode, dimension, question, turn)):
        return ""
    return question


QUESTION_DIMENSIONS = (
    ("medication_timing", MEDICINE_TIMING_QUESTION),
    ("duration", re.compile(r"^(?:for )?how long\b|कितने दिनों|எவ்வளவு நேரம்", re.I)),
    ("onset", re.compile(r"^when\b.{0,65}\b(?:start|begin|first|notice)\b|कब शुरू|எப்போது தொடங்", re.I)),
    ("severity", re.compile(r"^how (?:severe|bad|intense)\b|(?:out of|scale of) (?:ten|10)", re.I)),
    ("medication", re.compile(r"^(?:which|what|can you tell me).{0,55}\b(?:name|label|medication|medicine)\b", re.I)),
)


def question_dimension(question, proposed):
    # Keep model warning scope for P0 assessment of the question and an affirmed answer.
    return proposed if proposed == "warning" else next((dimension for dimension, pattern in QUESTION_DIMENSIONS
                                                        if pattern.search(question)), proposed)


RELATION = re.compile(r"\b(?:cause\w*|symptoms?|associated|include\w*|present\w*|characterized|common|features?)\b", re.I)
OPPOSITION = re.compile(r"\b(?:unrelated|not (?:associated|a symptom|cause|support)|does not cause|"
                        r"unlikely|argues against|exclude\w*)\b", re.I)
UNKNOWN_CONDITION = re.compile(r"\b(?:unknown|unspecified|possible|unclear|none|rule out|undetermined)\b", re.I)
SUPPORT_DIMENSIONS = {"symptom", "associated", "warning", "trigger", "measurement"}


def supported_features(topic, source, features):
    """A source sentence must connect its named condition to distinct observed features."""
    anchor = clinical_terms(topic)
    support, conflict = set(), set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", source["excerpt"]):
        words = clinical_terms(sentence)
        indexed = words - anchor
        matching = {index for index, words in enumerate(features) if words & indexed}
        if not anchor or not anchor <= words or not safe_text(sentence) or not matching:
            continue
        if OPPOSITION.search(sentence):
            conflict.update(matching)
        elif RELATION.search(sentence):
            support.update(matching)
    return support, conflict


async def evidence_for(proposal, episode):
    facts = [item for item in episode.current() if item.status in {"reported", "corrected"}
             and item.dimension in SUPPORT_DIMENSIONS]
    features = []
    for item in facts:
        for value in re.split(r"[,;]|\band\b", item.value, flags=re.I):
            words = clinical_terms(value)
            if words and not any(words <= prior or prior <= words for prior in features):
                features.append(words)
    if len(features) < 2:
        return [], "few_observations"
    observations = " ".join(item.value for item in episode.current() if item.status in {"reported", "corrected"})
    population = tuple(key for key, pattern in POPULATIONS.items() if re.search(pattern, observations, re.I))
    negatives = set().union(*(clinical_terms(item.value) for item in episode.current()
                              if item.status == "negative" and item.dimension in SUPPORT_DIMENSIONS))
    topics = []
    for value in re.split(r"[,;]", ",".join((proposal.p, proposal.a)))[:3]:
        topic = normalized(value).casefold()
        candidate = clinical_terms(topic)
        if (CORPUS_TOPIC.fullmatch(topic) and safe_text(topic) and not (CONTROL.search(topic) or UNKNOWN_CONDITION.search(topic))
                and candidate and not any(candidate <= existing for existing in features)
                and not any(candidate & clinical_terms(existing) for existing in topics)):
            topics.append(topic)
            if len(topics) == 2:
                break
    if not topics:
        return [], "no_named_candidate"

    async def retrieve(topic):
        mapped = sorted(set().union(*features))[:10]
        citations, mode = await aeducation(topic + " " + " ".join(mapped), purpose="education", patient_facing=True,
                                           claim_topic=topic, population=population, seconds=3)
        if mode.endswith("_conflict"):
            return None, mode
        checks = [(source, *supported_features(topic, source, features)) for source in citations]
        if any(conflict for _, _, conflict in checks):
            return None, "conflicting_excerpt"
        for source, support, _ in checks:
            distinct = {frozenset(features[index] & clinical_terms(source["excerpt"])) for index in support}
            if len(distinct) >= 2 and not (negatives & set().union(*distinct)):
                return (topic, source), mode
        return None, mode if not citations else "source_support_insufficient"

    matches = await asyncio.gather(*(retrieve(topic) for topic in topics))
    return [match for match, _ in matches if match], ",".join(mode for _, mode in matches)


CLARIFY = {
    "en": "What symptom or health concern would you like to discuss?",
    "hi": "आप किस लक्षण या स्वास्थ्य समस्या के बारे में बात करना चाहते हैं?",
    "ta": "எந்த அறிகுறி அல்லது உடல்நலக் கவலை பற்றிப் பேச விரும்புகிறீர்கள்?",
}
BUSY = {
    "en": "On-device assessment is busy. Please try again shortly.",
    "hi": "स्थानीय आकलन अभी व्यस्त है। कृपया थोड़ी देर में फिर कोशिश करें।",
    "ta": "சாதனத்தில் இயங்கும் மதிப்பீடு இப்போது பிஸியாக உள்ளது. சிறிது நேரம் கழித்து மீண்டும் முயற்சிக்கவும்.",
}
LOCAL_FAILURE = {
    "local_timeout": {
        "en": "The on-device assessment took too long. You can retry shortly.",
        "hi": "स्थानीय आकलन में अधिक समय लगा। आप थोड़ी देर में फिर कोशिश कर सकते हैं।",
        "ta": "சாதனத்தில் இயங்கும் மதிப்பீட்டிற்கு அதிக நேரம் ஆனது. சிறிது நேரம் கழித்து மீண்டும் முயற்சிக்கலாம்.",
    },
    "local_unavailable": {
        "en": "The on-device assessment is unavailable right now. You can retry when it is available.",
        "hi": "स्थानीय आकलन अभी उपलब्ध नहीं है। उपलब्ध होने पर फिर कोशिश करें।",
        "ta": "சாதனத்தில் இயங்கும் மதிப்பீடு இப்போது கிடைக்கவில்லை. கிடைக்கும்போது மீண்டும் முயற்சிக்கலாம்.",
    },
}
MEDICINE = {
    "en": "What is the exact name of the medicine on the label?",
    "hi": "लेबल पर दवा का पूरा नाम क्या है?",
    "ta": "லேபிளில் மருந்தின் முழுப் பெயர் என்ன?",
}
UNCERTAINTY = {
    "en": "I can’t determine the cause from this information. A clinician can assess the symptoms in context.",
    "hi": "इन जानकारियों से कारण तय नहीं किया जा सकता। डॉक्टर लक्षणों का मूल्यांकन कर सकते हैं।",
    "ta": "இந்தத் தகவலால் காரணத்தைத் தீர்மானிக்க முடியாது. மருத்துவர் அறிகுறிகளை மதிப்பிடலாம்.",
}
MEDICATION_UNCERTAINTY = {
    "en": "A pharmacist or prescribing clinician can check the medicine, timing and interactions for you.",
    "hi": "फार्मासिस्ट या दवा लिखने वाले डॉक्टर दवा, उसके समय और अन्य दवाओं के साथ उसके असर की जाँच कर सकते हैं।",
    "ta": "மருந்தாளர் அல்லது மருந்து எழுதிய மருத்துவர் மருந்து, அதன் நேரம் மற்றும் மற்ற மருந்துகளுடனான தொடர்பைச் சரிபார்க்கலாம்.",
}
ONSET = {"en": "When did this first start?", "hi": "यह पहली बार कब शुरू हुआ?", "ta": "இது முதலில் எப்போது தொடங்கியது?"}
MEDICATION_CHECK = {
    "en": "Do you take any medicines regularly?",
    "hi": "क्या आप नियमित रूप से कोई दवा लेते हैं?",
    "ta": "நீங்கள் தொடர்ந்து ஏதேனும் மருந்துகளை எடுத்துக்கொள்கிறீர்களா?",
}
MEDICATION_TAKEN_CHECK = {
    "en": "Have you already taken the medicine you’re asking about?",
    "hi": "क्या आपने वह दवा पहले ही ले ली है जिसके बारे में आप पूछ रहे हैं?",
    "ta": "நீங்கள் கேட்கும் மருந்தை ஏற்கனவே எடுத்துக்கொண்டீர்களா?",
}
COURSE = {
    "en": "How have the symptoms changed since they started?",
    "hi": "शुरू होने के बाद से लक्षणों में क्या बदलाव आया है?",
    "ta": "அறிகுறிகள் தொடங்கியதிலிருந்து எவ்வாறு மாறியுள்ளன?",
}


def known_medicine(episode):
    return any(item.dimension == "medication" and item.status in {"reported", "mentioned", "corrected"}
               and drug_label(item.value) for item in episode.current())


def other_medicines_denied(episode):
    return any(item.status == "negative" and OTHER_MEDICINES.search(item.value) for item in episode.current())


def fallback_question(episode, proposal, language, turn):
    if episode.medication:
        known = known_medicine(episode)
        if known and not confirmed_consumption(episode, ""):
            candidate = MEDICATION_TAKEN_CHECK[language]
            if add_question(episode, "medication_taken", candidate, turn):
                return candidate
        if known and other_medicines_denied(episode):
            return ""
        candidate = MEDICATION_CHECK[language] if known else MEDICINE[language]
        return candidate if add_question(episode, "history" if known else "medication", candidate, turn) else ""
    current = episode.current()
    if not current and proposal.i != "clinical":
        return ""
    used = {item.dimension for item in [*current, *episode.questions]}
    if not (used & {"onset", "duration"}):
        candidate = ONSET[language]
        return candidate if add_question(episode, "onset", candidate, turn) else ""
    if current and "progression" not in used and any(item.dimension in {"symptom", "associated"} and
                                                     item.status in {"reported", "corrected"} for item in current):
        candidate = COURSE[language]
        return candidate if add_question(episode, "progression", candidate, turn) else ""
    return ""


async def clinical_reply(state, language):
    proposal, episode = state["proposal"], state["episode"]
    question = checked_question(proposal, episode, state["turn"]) if (
        not episode.medication or language == "en" and (
            proposal.d in {"warning", "allergy", "history", "medication"} or MEDICINE_QUESTION.search(proposal.q))) else ""
    if not question:
        question = fallback_question(episode, proposal, language, state["turn"])
    # No diagnosis statement is emitted without a claim-level source check. Do not generate a second model response.
    started = perf_counter()
    evidence, mode = (await evidence_for(proposal, episode) if not episode.medication and language == "en"
                      else ([], "not_requested"))
    audit = {"mode": mode, "elapsed_ms": round(1000 * (perf_counter() - started)), "supported": len(evidence)}
    if evidence:
        topics = [topic for topic, _ in evidence]
        label = (f"One possibility to discuss with a clinician is {topics[0]}." if len(topics) == 1 else
                 f"Possibilities to discuss with a clinician include {topics[0]} and {topics[1]}.")
        return {"kind": "private_health", "text": label + " The sources describe features in common with what you reported. "
                "A clinician can assess which explanation fits and whether any testing is needed."
                + ("\n\n" + question if question else ""),
                "citations": [source for _, source in evidence], "_conversation_route": "qualified_evidence",
                "source_claims": [{"text": f"Reported features overlap with the reference for {topic}.", "citation": index}
                                  for index, (topic, _) in enumerate(evidence)],
                "_reasoning_evidence": audit}
    uncertainty = MEDICATION_UNCERTAINTY if episode.medication else UNCERTAINTY
    return {"kind": "private_health", "text": question or uncertainty[language],
            "_conversation_route": "focused_question" if question else "clinical_uncertainty", "_reasoning_evidence": audit}
