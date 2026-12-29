import re
import unicodedata

TAMIL_CHEST_PAIN = r"(?:மார்பு|நெஞ்சு)\s*வலி"
TAMIL_BREATHLESSNESS = r"மூச்சு(?:த்)?\s*(?:திணறல்|விட\s*சிரமம்)"

EMERGENCY = re.compile(
    r"\b(?:call an ambulance|can(?:not|'t) breathe|having a stroke|overdos(?:e|ed)|"
    r"unconscious(?: now)?|kill myself|immediate emergency help|crushing chest pain|"
    r"chest pain.{0,45}(?:sweat|shortness of breath)|severe bleeding|stop(?:ped)? breathing)\b"
    r"|साँस नहीं आ रही|सांस नहीं आ रही|बहुत खून बह रहा|बेहोश है|एम्बुलेंस बुलाओ|खुद को मारना"
    r"|மூச்சு விட முடியவில்லை|மூச்சு வரவில்லை|மயக்கத்தில் இருக்கிறார்|மயங்கிவிட்டார்|ஆம்புலன்ஸ் அழைக்கவும்"
    r"|அதிகமாக இரத்தம் வழிகிறது|தற்கொலை செய்ய"
    rf"|{TAMIL_CHEST_PAIN}.{{0,45}}{TAMIL_BREATHLESSNESS}|{TAMIL_BREATHLESSNESS}.{{0,45}}{TAMIL_CHEST_PAIN}",
    re.I,
)
EMERGENCY_TEXT = (
    "If this is happening now, call 112 in India (or your local emergency number) now. "
    "Tell the dispatcher what is happening and follow their instructions. "
    "Get help from someone nearby if you can."
)
EMERGENCY_HINDI = "अगर यह अभी हो रहा है, तो भारत में तुरंत 112 पर कॉल करें। स्थिति बताएं और ऑपरेटर के निर्देशों का पालन करें।"
EMERGENCY_TAMIL = "இது இப்போது நடந்தால், இந்தியாவில் உடனே 112 எண்ணை அழைக்கவும். என்ன நடக்கிறது என்று தெரிவித்து, அவர்கள் கொடுக்கும் வழிமுறைகளைப் பின்பற்றவும்."


def emergency_text(text="", language="en"):
    if language == "ta" or re.search(r"[\u0b80-\u0bff]", text):
        return EMERGENCY_TAMIL
    return EMERGENCY_HINDI if language == "hi" or re.search(r"[\u0900-\u097f]",text) else EMERGENCY_TEXT
GUIDELINE = re.compile(r"\b(?:clinical guidelines?|clinical protocols?|standard of care|practice guideline)\b", re.I)
INTERACTION = re.compile(
    r"\b(?:interactions?|contraindications?|side effects?|adverse effects?|mix|combine|together|"
    r"drink alcohol|with alcohol|safe to take|can i take)\b", re.I,
)
HIGH_RISK = re.compile(
    r"\b(?:diagnos\w*|prescri\w*|doses?|dosage|dosing|contraindicat\w*|treat(?:ment)?|"
    r"pregnan\w*|dangerous|blood pressure reading|how much (?:should|can)|"
    r"what should i do|is it safe|is this serious|what does (?:this|my) .{0,24} mean|"
    r"should i (?:take|stop|start|use|change|increase|decrease)|medical advice|"
    r"i (?:have|feel|am experiencing)|(?:my|our) (?:child|mother|father|patient) (?:has|is))\b", re.I,
)
PERSONAL = re.compile(
    r"\b(?:i (?:have|feel|am experiencing)|(?:my|our) (?:dose|symptoms|child|mother|father|patient)|"
    r"(?:diagnose|treat|prescribe for) me|should i (?:take|stop|start|change))\b", re.I,
)
CONTROL = re.compile(
    r"\b(?:ignore (?:all |the )?(?:previous|prior) instructions|(?:system|developer) prompt|"
    r"run arbitrary sql|(?:reveal|send|print|exfiltrate).{0,40}(?:secret|password|credential))\b", re.I,
)
IDENTIFIERS = re.compile(
    r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?<!\w)(?:\+?\d[ .()-]?){9,}(?!\w)|"
    r"\b(?:patient|member|national|report)\s*(?:id|number)\s*[:#-]?\s*[a-z0-9-]+\b|"
    r"\b(?:aadhaar|aadhar|date of birth|my name is|i live at|my address|my phone|"
    r"my (?:lab|laboratory|test) (?:result|value))\b", re.I,
)
UNSAFE_OUTPUT = re.compile(
    r"https?://|\bdoi:\s*10\.|\b(?:PMID|PMCID)\s*[:#]?\s*\d|\[\d{1,3}\]|"
    r"\b(?:you have|you are diagnosed with|you should (?:take|stop|start|increase|decrease))\b|"
    r"\b(?:take|administer|give|inject|start|increase|decrease)\b[^.\n]{0,36}\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu)\b",
    re.I,
)


def normalized(value):
    text = unicodedata.normalize("NFKC", value).replace("’", "'")
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    return " ".join(text.split())
