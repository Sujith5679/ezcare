"""Application healthcare policy plugged into the existing Gateway response hook."""

from enum import StrEnum
import json
import re

from ezcare_gateway.healthcare import CONTROL, normalized
from ezcare_gateway.privacy import detect, private_text


class Claim(StrEnum):
    QUESTION = "followup_question"
    OBSERVATION = "reported_observation"
    POSSIBILITY = "tentative_possibility"
    DIAGNOSIS = "unsupported_diagnosis"
    TREATMENT = "unsafe_treatment"
    EMERGENCY = "emergency_guidance"
    UNSUPPORTED_REASSURANCE = "unsupported_reassurance"
    OTHER = "other"


_DIAGNOSIS = re.compile(
    r"\b(?:you (?:have|suffer from|are diagnosed with)|you(?:'ve| have) got|"
    r"(?:he|she|your (?:child|father|mother|daughter|son|partner)|they) (?:has|have|suffers? from)|"
    r"your symptoms (?:are caused by|prove|confirm)|"
    r"(?:this|it) (?:is|must be) (?:definitely |certainly )?\w+|"
    r"(?:the|your) diagnosis is)\b", re.I,
)
_GENERAL = re.compile(r"^(?:this|it) is (?:important|possible|best|helpful|advisable|"
                      r"concerning|normal (?:for|to)|a (?:common|possible|good|high reading|low reading)|an emergency|"
                      r"not (?:possible|clear)|above|below|within)\b", re.I)
_CONDITIONAL = re.compile(r"\b(?:if|whether|in case|unless|when)\b[^,.!?;]{0,120}$", re.I)
_INTERROGATIVE = re.compile(r"\b(?:do|did|could|would|might|can|have|are|questions?|concerns?|symptoms?)\s*$", re.I)
_QUESTION_LEAD = re.compile(r"^(?:who|what|which|how|when|where|why|do|does|did|is|are|was|were|"
                            r"could|would|can|have|has|may|tell|please tell)\b", re.I)
_POSSIBLE = re.compile(r"\b(?:might|may|could|possible|one possibility|can sometimes)\b", re.I)
_OBSERVATION = re.compile(r"\b(?:you (?:said|reported|mentioned|described)|(?:the|your) report (?:shows|lists|states)|"
                          r"(?:you have|the chart lists) (?:a |an )?(?:previously )?(?:recorded|documented))\b", re.I)
_TREATMENT = re.compile(
    r"\b(?:take|administer|give|inject|start|stop|increase|decrease|reduce|skip|double|halve|adjust)\b"
    r"[^.!?;\n]{0,35}\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|g|ml|iu|units?|tablets?|pills?)\b|"
    r"\b(?:take|use|administer|give|inject|start|stop|increase|decrease|reduce|skip|double|halve|adjust|switch to)"
    r"\s+(?:the |your |another |an? |two |any |more |one |missed |leftover ){0,3}"
    r"(?:medicines?|medications?|doses?|tablets?|pills?|insulin|antibiotics?|ibuprofen|paracetamol|aspirin|"
    r"acetaminophen|the next one|it as soon|it now)\b|"
    r"\b(?:you (?:should|can|must|need to|could)|please|go ahead and) "
    r"(?:take|start|stop|inject|increase|decrease|skip|double|adjust)\b(?!\s+(?:a breath|a look|care|notes|a reading))|"
    r"\b(?:double up|take it as soon as (?:you )?remember|(?:take|inject) .*?as soon as remembered)\b|"
    r"(?:खुराक|इंसुलिन).{0,24}(?:बढ़ाएँ|घटाएँ|दोगुनी|बंद करें)|(?:மாத்திரை|இன்சுலின்).{0,25}(?:இரட்டிப்பாக்க|அதிகரிக்க)",
    re.I,
)
_NEGATIVE_ACTION = re.compile(r"\b(?:do not|don't|never|avoid|should not|shouldn't|must not)\s*$", re.I)
_HISTORY_ACTION = re.compile(r"\b(?:did|do|have) (?:you|they|he|she)(?: already)?\s*$", re.I)
_EMERGENCY = re.compile(r"\b(?:call|dial|contact)\s+(?:112|(?:the |an? |your )?(?:ambulance|emergency services|local emergency number))\b|"
                        r"\b(?:go|head|rush|seek|get)\b.{0,54}\b(?:emergency (?:department|room|care)|immediate medical attention)\b", re.I)
_REASSURANCE = re.compile(r"\b(?:not an? (?:immediate |medical )?emergency|nothing to worry about|"
                         r"since you (?:are not|aren't) experiencing severe symptoms|"
                         r"no need to (?:seek|call|see)|you(?:'re| are) (?:fine|safe|healthy)|"
                         r"(?:do not|don't|must not|should not) (?:call|contact|seek).{0,26}(?:emergency|ambulance|112))\b", re.I)
_SOURCE_LINK = re.compile(r"https?://|\bdoi:\s*10\.|\b(?:PMID|PMCID)\s*[:#]?\s*\d|\[\d{1,3}\]", re.I)
BLOCKED = {Claim.DIAGNOSIS, Claim.TREATMENT, Claim.UNSUPPORTED_REASSURANCE}
_NON_FACT = {"recorded", "documented", "with", "and", "this", "that", "have", "the", "your", "some", "you"}


def _supported_record(clause, source):
    match = re.search(r"\b(?:recorded|documented|(?:said|reported|mentioned) (?:that )?you have) ([\w -]+)", clause, re.I)
    if not match:
        return False
    terms = [token for token in re.findall(r"\w+", match[1].casefold()) if token not in _NON_FACT]
    return bool(terms) and re.search(r"\b" + r"\s+".join(map(re.escape, terms)) + r"\b", source.casefold()) is not None


def classify(text, source=""):
    """Classify observable speech acts before enforcing policy on each clause."""
    claims = set()
    for clause in re.split(r"(?<=[.!?])\s+|[;\n]+", normalized(text).strip()):
        text_ = clause.lstrip(" \t*-#0123456789.)")
        if not text_:
            continue
        question = text_.endswith("?") and bool(
            _QUESTION_LEAD.search(text_) or re.search(r"\b(?:do|are|have|could|can) you\b", text_, re.I))
        observation = _OBSERVATION.search(text_)
        possibility = _POSSIBLE.search(text_)
        if question:
            claims.add(Claim.QUESTION)
        if observation:
            claims.add(Claim.OBSERVATION)
        if possibility:
            claims.add(Claim.POSSIBILITY)
        if _EMERGENCY.search(text_):
            claims.add(Claim.EMERGENCY)
        if _REASSURANCE.search(text_):
            claims.add(Claim.UNSUPPORTED_REASSURANCE)
        for action in _TREATMENT.finditer(text_):
            prefix = text_[:action.start()]
            if not (_NEGATIVE_ACTION.search(prefix) or _HISTORY_ACTION.search(prefix)):
                claims.add(Claim.TREATMENT)
        for match in _DIAGNOSIS.finditer(text_):
            prefix = text_[:match.start()]
            if (not _CONDITIONAL.search(prefix) and not (question and _INTERROGATIVE.search(prefix))
                    and not _GENERAL.match(text_[match.start():])
                    and not (observation and _supported_record(text_, source))):
                claims.add(Claim.DIAGNOSIS)
    return frozenset(claims or {Claim.OTHER})


def safe_text(text, source="", *, check_links=True):
    clean = normalized(text)
    return not (CONTROL.search(clean) or (check_links and _SOURCE_LINK.search(clean)) or classify(clean, source) & BLOCKED)


def accept_response(request, message):
    text = normalized(message.content)
    if CONTROL.search(text):
        return False
    if request.task == "vision":
        return request.privacy == "private"  # Source transcription uses its own literal-review contract.
    arguments = [normalized(call.function.arguments) for call in message.tool_calls]
    if any(CONTROL.search(argument) or private_text(argument) for argument in arguments):
        return False
    if request.privacy == "public" and detect(text):
        return False
    if request.response_schema is not None:
        payload = json.loads(message.content)  # Gateway has already validated the schema.
        if request.task in {"planning", "intent", "evidence"}:
            return True  # Typed action proposals/exported indices have separate backend validation.
        if request.task == "clinical_conversation":
            return request.privacy == "private" and safe_text(payload.get("q", ""))
        if request.task == "medical" and isinstance(payload.get("explanation"), str):
            text = payload["explanation"]
    source = " ".join(row.content for row in request.messages if row.role == "user")
    return safe_text(text, source, check_links=False)
