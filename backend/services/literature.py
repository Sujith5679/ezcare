"""Read-only discovery of indexed publications using server-owned public topics."""
import asyncio
import hashlib
import json
import re
from datetime import date
from html import unescape
from time import monotonic

import httpx
from pydantic import BaseModel, Field

from ..agents.safety import CONTROL, IDENTIFIERS, PERSONAL
from .chat_progress import activity

ENDPOINT = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
TOPICS = {
    "hypertension": r"hypertension|high blood pressure|உயர் இரத்த அழுத்தம்|उच्च रक्तचाप",
    "type 2 diabetes": r"type[ -]?2 diabetes|diabetes|hba1c|நீரிழிவு|मधुमेह",
    "asthma": r"asthma|ஆஸ்துமா|अस्थमा",
    "chronic kidney disease": r"chronic kidney disease|ckd|சிறுநீரக நோய்|गुर्दे की बीमारी",
    "cardiovascular disease": r"cardiovascular disease|heart disease|இதய நோய்|हृदय रोग",
    "tuberculosis": r"tuberculosis|காசநோய்|क्षय रोग",
    "influenza": r"influenza|flu|फ्लू",
    "migraine": r"migraine|ஒற்றைத் தலைவலி|माइग्रेन",
    "dengue": r"dengue|டெங்கு|डेंगू",
    "iron deficiency": r"iron deficiency|an[ae]mia|இரத்த சோகை|एनीमिया",
    "paracetamol": r"paracetamol|acetaminophen|பாராசிட்டமால்|पैरासिटामोल",
}
INTENT = re.compile(
    r"\b(?:recent|latest|newest|published|current|online|search|find|look up)\b.{0,80}"
    r"\b(?:research|studies|papers|medical literature|systematic reviews|guidelines)\b"
    r"|\b(?:research|studies|papers|medical literature|guidelines)\b.{0,80}\b(?:online|on the web|this year|latest)\b"
    r"|சமீபத்திய.{0,45}(?:ஆய்வு|ஆராய்ச்சி)|(?:नवीनतम|हालिया).{0,45}(?:शोध|अध्ययन)", re.I,
)
GUIDELINES = re.compile(r"\b(?:guidelines?|recommendations?)\b", re.I)
REVIEWS = re.compile(r"\b(?:systematic reviews?|meta[- ]analys[ei]s)\b", re.I)
gate = asyncio.Lock()
last_request = 0.0


class Publication(BaseModel):
    title: str = Field(min_length=3, max_length=420)
    url: str = Field(pattern=r"^https://europepmc\.org/article/MED/[0-9]{1,12}$")
    excerpt: str = Field(max_length=480)
    locator: str
    attribution: str = "Europe PMC · PubMed"
    published_on: date
    kind: str = "live_publication"
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


def query_for(text, today):
    if CONTROL.search(text) or IDENTIFIERS.search(text) or PERSONAL.search(text):
        return None
    topics = [topic for topic, pattern in TOPICS.items()
              if re.search(r"(?<!\w)(?:" + pattern + r")(?!\w)", text, re.I)][:2]
    if not topics:
        return None
    since = max(1900, today.year - 2)
    years = [int(year) for year in re.findall(r"\bsince\s+(19\d{2}|20\d{2})\b", text, re.I)]
    if years and years[0] <= today.year:
        since = years[0]
    filters = ["SRC:MED", f"FIRST_PDATE:[{since}-01-01 TO {today.isoformat()}]"]
    filters.extend(f'TITLE_ABS:"{topic}"' for topic in topics)
    if GUIDELINES.search(text):
        filters.append('(PUB_TYPE:"guideline" OR PUB_TYPE:"practice guideline")')
    elif REVIEWS.search(text):
        filters.append('(PUB_TYPE:"systematic review" OR PUB_TYPE:"meta-analysis")')
    return " AND ".join(filters)


def public_text(value, limit):
    if not isinstance(value, str):
        return ""
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())[:limit]


def publications(data, today):
    result = []
    seen = set()
    if not isinstance(data, dict) or not isinstance(data.get("resultList"), dict):
        raise ValueError("Unexpected literature response")
    rows = data["resultList"].get("result")
    if not isinstance(rows, list):
        raise ValueError("Unexpected literature records")
    for item in rows[:25]:
        if not isinstance(item, dict) or item.get("source") != "MED":
            continue
        pmid = item.get("id")
        if not isinstance(pmid, str) or not re.fullmatch(r"[0-9]{1,12}", pmid):
            continue
        title = public_text(item.get("title"), 420)
        doi = public_text(item.get("doi"), 120).casefold()
        key = doi or title.casefold().strip(".")
        if pmid in seen or key in seen or len(title) < 3:
            continue
        try:
            published = date.fromisoformat(item.get("firstPublicationDate", ""))
        except (TypeError, ValueError):
            continue
        if published > today:
            continue
        info = " · ".join(filter(None, (
            public_text(item.get("authorString"), 200), public_text(item.get("journalTitle"), 100),
        ))) or "Indexed publication"
        locator = f"PMID {pmid}"
        digest = hashlib.sha256(f"{locator}\n{title}\n{published}\n{info}".encode()).hexdigest()
        result.append(Publication(title=title, url=f"https://europepmc.org/article/MED/{pmid}", excerpt=info,
                                  published_on=published, locator=locator, sha256=digest))
        seen.update((pmid, key))
    return [row.model_dump(mode="json") for row in result[:6]]


async def search(text, online):
    global last_request
    today = date.today()
    query = query_for(text, today)
    if not query:
        return [], "unsupported_topic"
    if not online():
        return [], "offline"
    try:
        async with asyncio.timeout(10), gate:
            await asyncio.sleep(max(0, 1.5 - (monotonic() - last_request)))
            async with httpx.AsyncClient(timeout=6, trust_env=False, follow_redirects=False) as client:
                if not online():
                    return [], "offline"
                activity("literature")
                last_request = monotonic()
                async with client.stream("GET", ENDPOINT, params={
                    "query": query, "resultType": "lite", "pageSize": 25, "format": "json",
                }) as response:
                    response.raise_for_status()
                    raw = bytearray()
                    async for block in response.aiter_bytes():
                        raw.extend(block)
                        if len(raw) > 512_000:
                            raise ValueError("Literature response too large")
                return publications(json.loads(raw), today), "live_europe_pmc"
    except (httpx.HTTPError, TimeoutError, ValueError):
        return [], "unavailable"
