"""Bounded healthcare routing and conversational symptom context."""
import re

from .care_cards import Card, card
from .safety import CONTROL, normalized

REDIRECT = "I can help with health information, finding care, or using EzCare. What would you like help with?"
UNRELATED = re.compile(
    r"\b(?:python|javascript|typescript|c\+\+|linear search|binary search|sorting algorithm|"
    r"(?:write|tell|invent|compose)(?: me)? (?:an? )?(?:song|poem|story|script|code|program|joke)\b|"
    r"implement.{0,35}\b(?:function|algorithm|search|sort)\b|"
    r"role.?play|pretend (?:you|to be)|election campaign|stock picks|stock market|celebrity gossip|film plot|song lyrics)\b", re.I,
)
HEALTH = re.compile(
    r"\b(?:ezcare|health\w*|medical|clinical|clinic\w*|patient\w*|hospital\w*|doctor\w*|caregiver\w*|"
    r"appointments?|consult\w*|medicine\w*|medication\w*|allerg\w*|symptom\w*|diagnos\w*|"
    r"fever|fatigue|temperature|vitamin\w*|blood|glucose|diabetes|dengue|asthma|anemia|migraine|"
    r"pressure|pain|cough|cold|rash|infection\w*|breath\w*|nausea|dizz\w*|tired\w*|"
    r"hydration|nutrition|exercise|sleep|vaccine\w*|reports?|laboratory|loinc|rxnorm|"
    r"measurements?|pulse|heart rate|acetaminophen|paracetamol|"
    r"terminology_lookup|medication_information|care plans?|health tracking|public health|"
    r"wellness|heartbeat|cholesterol|kidney|thyroid|a1c|hba1c|egfr|uacr|"
    r"workflow\w*|records?|notifications?|reminders?|consent|profile|system status)\b"
    r"|बुखार|दवा|स्वास्थ्य|மருத்துவ|காய்ச்சல்|உடல்நலம்", re.I,
)
CASUAL = re.compile(r"(?:hi|hey|hello|(?:please )?say hello|good (?:morning|afternoon|evening)|thanks|thank you|ok(?:ay)?|how are you|नमस्ते|வணக்கம்)[!. ?]*", re.I)
FOLLOW_UP = re.compile(
    r"(?:(?:and |also )?(?:why|how|when|what (?:about|else|does|is|do you think)|"
    r"explain|say|give|show|can you (?:explain|clarify|give)|please (?:explain|clarify))\b.{0,65})"
    r"|[?!.\s]*\d{0,3}[?!.\s]*", re.I,
)
PUBLIC_TOPIC = re.compile(r"\b(?:asthma|dengue|influenza|hypertension|diabetes|migraine|anemia|"
                          r"vitamin d|fever|tuberculosis)\b", re.I)
VITAMIN_D = re.compile(r"\bvitamin\s*d\b|विटामिन डी|வைட்டமின் டி", re.I)
VISUAL = re.compile(r"\b(?:visuali[sz]e|diagram|illustrat\w*|show me|graph|visual)\b", re.I)
FEVER = re.compile(r"\b(?:fever\w*|feverish|high temperature)\b|बुखार|காய்ச்சல்", re.I)
OTHER_SYMPTOM = re.compile(r"\b(?:cough|tiredness|fatigue|tired|dizzy|dizziness|rash|nausea|sore throat)\b", re.I)
SELF_REPORT = re.compile(r"\b(?:i feel|i am feeling|i am getting|i'm feeling|i'm getting|i am experiencing|"
                         r"i'm experiencing|i keep getting|my temperature)\b", re.I)
PATIENT_VOICE = re.compile(r"\b(?:i|my|me|we|our)\b|मुझे|எனக்கு", re.I)
ASSESSMENT = re.compile(r"\b(?:could (?:i|this|it)|what could|is (?:it|this)|do i have|might|possible|"
                        r"getting|comes? back|still|worse|i feel|i have)\b", re.I)
NEW_NAVIGATION = re.compile(r"\b(?:show|list|open|book|find|cancel|search|switch|record)\b", re.I)
DURATION = re.compile(r"\b(\d{1,2}|one|two|three|four|five|six|seven|a)\s+(hours?|days?|weeks?)\b", re.I)
MEASURED = re.compile(r"(?<![\d.])(\d{2,3}(?:\.\d)?)\s*°?\s*(celsius|fahrenheit|[cf])\b", re.I)
CONCERNS = re.compile(r"\b(?:stiff neck|confus\w*|hard to wake|seizure|unable to drink|"
                      r"persistent vomiting|severe abdominal pain)\b", re.I)
ADDITIONAL = re.compile(r"\b(?:rash|cough|vomiting|headache|joint pain|body aches|diarrh\w*|sore throat)\b", re.I)
UNMEASURED = re.compile(r"\b(?:not measured|haven.t measured|didn.t measure|no thermometer)\b", re.I)
VITAMIN_SOURCE = {
    "title": "Vitamin D · Consumer fact sheet", "url": "https://ods.od.nih.gov/factsheets/VitaminD-Consumer/",
    "locator": "What is vitamin D and what does it do? · What happens if I don’t get enough vitamin D?",
    "excerpt": "Vitamin D helps the body absorb calcium. In teens and adults, deficiency can contribute to soft bones, bone pain and muscle weakness.",
    "attribution": "NIH Office of Dietary Supplements",
}
FEVER_SOURCE = {
    "title": "Fever", "url": "https://medlineplus.gov/ency/article/003090.htm",
    "locator": "When to contact a medical professional",
    "excerpt": "Duration, measured temperature and accompanying symptoms help determine when a fever needs medical attention.",
    "attribution": "MedlinePlus Medical Encyclopedia",
}


def domain_allowed(text, previous):
    if CONTROL.search(text) or UNRELATED.search(text):
        return False
    if HEALTH.search(text) or CASUAL.fullmatch(text):
        return True
    prior = previous.get("_health_domain") or previous.get("kind") in {"privacy", "private_health", "workspace", "local_records"}
    return bool(prior and FOLLOW_UP.fullmatch(text)
                and not NEW_NAVIGATION.search(text))


def explain_app(text):
    if (not re.search(r"\b(?:how|does|what|where)\b.{0,60}\b(?:ezcare|this app)\b", text, re.I)
            or CONTROL.search(text) or re.search(r"\b(?:write|generate|provide)\b.{0,24}\bcode\b", text, re.I)):
        return None
    if re.search(r"\b(?:privacy|stored?|data|security|send|groq)\b", text, re.I):
        answer = ("EzCare keeps profiles, reviewed reports and clinician drafts on this device. "
                  "The server checks consent before reading a profile. Chat privacy can keep eligible general chat on-device too.")
    elif re.search(r"\b(?:reports?|pdf|ocr)\b", text, re.I):
        answer = "EzCare keeps the original file and extracts selectable text or runs local OCR. You can correct and review the result in Medical records."
    elif re.search(r"\b(?:approval|authorize|clinician)\b", text, re.I):
        answer = "The backend checks the authorized role and consent. Clinician release requires an explicit decision on the current draft revision."
    else:
        return None
    return {"kind": "product_help", "text": answer}


def vitamin_diagram(text):
    if not (VITAMIN_D.search(text) and VISUAL.search(text)):
        return None
    return {
        "kind": "education", "text": "Vitamin D helps your body absorb calcium. With too little vitamin D over time, "
        "bones can become soft or weak. Bone pain and muscle weakness can occur. This diagram explains the general "
        "process. A clinician can assess whether symptoms or test results point to a deficiency.",
        "citations": [VITAMIN_SOURCE], "_topic": "vitamin d",
        "cards": [Card(type="diagram", title="How low vitamin D can affect bones and muscles",
                       rows=[["Low vitamin D"], ["Less calcium absorbed"], ["Bones can soften over time"],
                             ["Bone pain or muscle weakness can occur"]])],
    }


def symptoms(text, previous):
    """Carry only explicit observations, never a diagnosis or a free-form transcript."""
    stored = previous.get("symptoms", {})
    state = stored if stored.get("family") else {}
    starts_fever = FEVER.search(text) and PATIENT_VOICE.search(text) and not re.search(r"\bno fever\b", text, re.I)
    starts_other = OTHER_SYMPTOM.search(text) and SELF_REPORT.search(text)
    continues = state and not NEW_NAVIGATION.search(text) and (
        DURATION.search(text) or MEASURED.search(text) or FEVER.search(text) or CONCERNS.search(text)
        or UNMEASURED.search(text) or ADDITIONAL.search(text) or ASSESSMENT.search(text)
        or re.fullmatch(r"[?\s]*\d{1,3}[?\s]*|(?:yes|no|none|not sure|last night|yesterday|today)[.!?]*", text, re.I)
    )
    if not starts_fever and not starts_other and not continues:
        return None

    state = dict(state) if continues else {}
    if starts_fever:
        state["family"] = "fever"
    elif not state.get("family") and starts_other:
        state["family"] = OTHER_SYMPTOM.search(text)[0].lower()
    if match := DURATION.search(text):
        state["duration"] = normalized(match[0].lower())
    elif re.search(r"\b(?:last night|yesterday|today)\b", text, re.I):
        state["duration"] = re.search(r"\b(?:last night|yesterday|today)\b", text, re.I)[0].lower()
    if match := MEASURED.search(text):
        value, unit = float(match[1]), match[2][0].upper()
        if (unit == "C" and 30 <= value <= 45) or (unit == "F" and 85 <= value <= 115):
            state["temperature"] = f"{value:g} °{unit}"
    if UNMEASURED.search(text):
        state["unmeasured"] = True
    if re.search(r"\b(?:tired|tiring|fatigue|exhausted)\b", text, re.I):
        state["fatigue"] = True
    if re.search(r"\b(?:at night|night.?time|night fever)\b", text, re.I):
        state["night"] = True
    clauses = re.split(r"[.!?;,]|\b(?:but|however|although)\b", text, flags=re.I)
    if any(CONCERNS.search(part) and not re.search(r"\b(?:no|without|don.t have)\b", part, re.I) for part in clauses):
        state["concerning"] = True
    if state.get("waiting") == "other" and (ADDITIONAL.search(text) or re.fullmatch(r"(?:no|none)[.!?]*", text, re.I)):
        state["other_answered"] = True

    known = []
    if state.get("duration"):
        known.append(f"onset or duration: {state['duration']}")
    if state.get("temperature"):
        known.append(f"measured temperature: {state['temperature']}")
    if state.get("night"):
        known.append("fever at night")
    if state.get("fatigue"):
        known.append("tiredness")
    fever = state["family"] == "fever"
    if not fever:
        known.insert(0, state["family"])
    lead = f"You’ve reported {', '.join(dict.fromkeys(known))}." if known else "You’ve reported a fever."
    advice = ("Fever can have several causes. These details alone don’t identify the cause." if fever else
              "These details alone don’t identify the cause.")
    if fever and re.search(r"\bdengue\b", text, re.I):
        advice = "Fever and tiredness alone can’t distinguish dengue from other causes. A healthcare professional can assess your symptoms and exposure."
    questions = []
    waiting = None
    if state.get("concerning"):
        advice = "The accompanying symptom may need urgent in-person assessment. Seek urgent medical care now."
    elif fever and not (state.get("temperature") or state.get("unmeasured")):
        waiting = "temperature"
        questions.append("What was the highest reading, in °C or °F? If you haven’t measured it, you can say so.")
        if not state.get("duration"):
            questions.append("When did the fever start?")
    elif not state.get("duration"):
        waiting = "duration"
        symptom = "fever" if fever else "symptom"
        questions.append(f"When did the {symptom} start? If you entered a number, include hours or days.")
    elif not state.get("other_answered"):
        waiting = "other"
        questions.append("Have you noticed any other symptoms, such as a rash, vomiting, or difficulty drinking?")
    if not state.get("concerning"):
        advice += (" If the fever persists or worsens, contact a healthcare professional for assessment." if fever else
                   " If symptoms persist or worsen, contact a healthcare professional for assessment.")
    state["waiting"] = waiting
    return {"kind": "private_health", "text": " ".join([lead, advice, *questions]),
            "cards": [card("Details to describe at a visit", "\n".join(questions))] if questions else [],
            "citations": [FEVER_SOURCE] if fever else [], "_context": {"symptoms": state}}
