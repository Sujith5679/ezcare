"""Local education about a blood pressure reading, without a diagnosis or a chart write."""
import re

from .safety import CONTROL, normalized

_PRESSURE = re.compile(r"\b(?:bp|blood pressure|mm\s*hg)\b|ब्लड प्रेशर|रक्तचाप", re.I)
_PAIR = re.compile(r"(?<![\d/])(\d{2,3})\s*(?:[/⁄]|\bover\b)\s*(\d{2,3})(?![\d/])", re.I)
_RECORD = re.compile(r"^(?:please\s+)?(?:record|log|track|save|add|show|list)\b", re.I)
_QUESTION = re.compile(
    r"^(?:(?:and |so )?(?:is (?:it|that|this) (?:normal|okay|ok|low|high|safe|bad|serious)|"
    r"what (?:does (?:it|that|this|the reading) mean|should i do(?: now)?|about (?:it|that|this|the reading))|"
    r"should i (?:worry|recheck|check again)|yes|no(?: symptoms|[, ]+i feel fine)?|i feel fine)|"
    r"\d{2,3}\s+(?:is\s+)?(?:low|high|normal))[\s?!.]*$", re.I,
)
_SYMPTOMS = re.compile(r"\b(?:dizz\w*|light[ -]?headed\w*|faint\w*|pass(?:ed|ing) out|blurred vision)\b", re.I)
_FATIGUE = re.compile(r"\b(?:tired|fatigue|lazy|weak|sluggish)\b", re.I)
_ADULT_RANGE_EXCEPTION = re.compile(r"\b(?:pregnan\w*|postpartum|child|teen\w*|baby|infant)\b", re.I)

_LOW_SOURCE = {
    "title": "Low blood pressure", "url": "https://www.nhs.uk/conditions/low-blood-pressure-hypotension/",
    "excerpt": "Low blood pressure may occur with or without symptoms such as dizziness or fainting.",
    "locator": "Symptoms of low blood pressure", "attribution": "NHS",
}
_HOME_SOURCE = {
    "title": "Home blood pressure monitoring",
    "url": "https://www.heart.org/en/health-topics/high-blood-pressure/understanding-blood-pressure-readings/monitoring-your-blood-pressure-at-home",
    "excerpt": "Rest quietly before measuring and take two readings a minute apart.",
    "locator": "How to use a home blood pressure monitor", "attribution": "American Heart Association",
}
_DIZZY_SOURCE = {
    "title": "Dizziness", "url": "https://www.nhs.uk/symptoms/dizziness/",
    "excerpt": "Lying down until dizziness passes and getting up slowly can help reduce the risk of falling.",
    "locator": "What to do if you feel dizzy", "attribution": "NHS",
}
_FATIGUE_SOURCE = {
    "title": "When blood pressure is too low",
    "url": "https://www.heart.org/en/health-topics/high-blood-pressure/the-facts-about-high-blood-pressure/low-blood-pressure-when-blood-pressure-is-too-low",
    "excerpt": "Fatigue can occur with low blood pressure. A single reading needs to be considered in the context of symptoms and other health concerns.",
    "locator": "Symptoms of low blood pressure", "attribution": "American Heart Association",
}


def pressure_reply(text, context, language):
    clean = normalized(text)
    has_context = context.get("private_topic") == "blood_pressure"
    pairs = list(_PAIR.finditer(clean))
    pair = pairs[-1] if pairs else None
    named = bool(_PRESSURE.search(clean))
    if CONTROL.search(clean) or _RECORD.match(clean):
        return None
    if not ((pair and (named or has_context)) or (has_context and (
            _QUESTION.fullmatch(clean) or _SYMPTOMS.search(clean) or _FATIGUE.search(clean)
            or re.search(r"\b(?:medication|pills?|dose)\b", clean, re.I)))):
        return None

    hindi = language == "hi"
    low = (int(pair[1]) < 90 or int(pair[2]) < 60) if pair else bool(context.get("low_pressure"))
    citations = [_HOME_SOURCE]
    if low:
        citations.insert(0, _LOW_SOURCE)
    guidance = None
    reading = ""
    if _ADULT_RANGE_EXCEPTION.search(clean):
        reply = ("गर्भावस्था, प्रसव के बाद और बच्चों के लिए अलग मानक हो सकते हैं। इस माप के बारे में अपनी देखभाल टीम से बात करें।"
                 if hindi else "Blood pressure is interpreted differently during pregnancy, after delivery and in children. "
                 "Ask the appropriate care team about this reading.")
    elif any(int(value[1]) > 180 or int(value[2]) > 120 for value in pairs):
        reply = ("कम से कम एक माप बहुत ऊँचा है। सीने में दर्द, साँस लेने में दिक्कत, अचानक कमजोरी या बोलने में दिक्कत हो तो तुरंत आपात मदद लें। "
                 "अगर ऐसे लक्षण नहीं हैं, तो एक मिनट बाद फिर मापें। अगर माप इतना ही ऊँचा है, तो तुरंत चिकित्सक से बात करें।"
                 if hindi else "At least one reading is very high. If you have chest pain, trouble breathing, sudden weakness "
                 "or trouble speaking, call your local emergency number now. Otherwise, recheck in one minute and contact a clinician "
                 "right away if it’s still that high.")
    elif _SYMPTOMS.search(clean) or (has_context and re.fullmatch(r"yes[!.]?", clean, re.I)):
        reply = ("अगर चक्कर आ रहे हैं या बेहोशी जैसा लग रहा है, तो गिरने से बचने के लिए बैठें या लेटें और चिकित्सक से बात करें।"
                 if hindi else "If you feel dizzy or faint, sit or lie down to avoid a fall and contact a clinician. "
                 "If you passed out and haven’t fully recovered, call your local emergency number now.")
        citations.append(_DIZZY_SOURCE)
    elif re.search(r"\b(?:medication|pills?|dose)\b", clean, re.I):
        reply = ("रक्तचाप की दवा में बदलाव करने से पहले दवा लिखने वाले चिकित्सक से बात करें।"
                 if hindi else "If you’re taking blood pressure medicine, check with your prescriber before making any changes.")
    elif has_context and re.fullmatch(r"(?:no(?: symptoms|[, ]+i feel fine)?|i feel fine)[!.]*", clean, re.I):
        reply = ("अगर अभी कोई लक्षण नहीं है, तो आराम करने के बाद दोबारा माप लें। अगर माप बार-बार सामान्य से अलग आए, तो चिकित्सक से बात करें।"
                 if hindi else "If you’re feeling well, recheck after resting. Share readings that keep differing from your usual range "
                 "with your clinician.")
    else:
        if pair:
            reading = f"{pair[1]}/{pair[2]} mmHg. "
            if int(pair[2]) < 60:
                reading += "नीचे वाला अंक 60 से कम है। " if hindi else "The bottom number is below 60. "
            if int(pair[1]) < 90:
                reading += "ऊपर वाला अंक 90 से कम है। " if hindi else "The top number is below 90. "
        guidance = (
            "एक माप से तय नहीं होता कि कोई समस्या है या नहीं। अगर आप ठीक महसूस कर रहे हैं, तो पाँच मिनट शांति से बैठकर "
            "एक मिनट के अंतर से दोबारा दो माप लें। अगर माप बार-बार सामान्य से अलग आए, तो चिकित्सक से बात करें। क्या आपको चक्कर आ रहे हैं?"
            if hindi else "One reading can’t tell whether there’s a problem. If you feel well, sit quietly for five minutes, "
            "then recheck twice, one minute apart. If readings keep differing from your usual range, check with a clinician. "
            "Are you feeling dizzy or faint?"
        )
        reply = reading + guidance
        if low and _FATIGUE.search(clean):
            citations.append(_FATIGUE_SOURCE)
    return {"kind": "private_health", "text": reply, "citations": citations,
            "_observed": reading.strip(), "_guidance": guidance,
            "_context": {"private_topic": "blood_pressure", "low_pressure": low}}
