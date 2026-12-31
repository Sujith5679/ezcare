"""Natural-language lookup using the installed India directory for locality resolution."""
import asyncio
import re

from pydantic import BaseModel, ConfigDict, Field

from ... import config
from ..privacy import sensitive
from .contracts import PLACES, Preferences, SPECIALTIES
from .search import cached_map, search

SPECIALTY = dict(zip(SPECIALTIES, (
    r"general (?:physician|medicine)", r"cardiolog\w*|heart specialist", r"dermatolog\w*|skin specialist",
    r"pa?ediatr\w*|pediatr\w*", r"ortho\w*", r"ophthalm\w*|eye specialist", r"dent\w*",
), strict=True))
CITIES = {key.replace("_", " "): key for key in PLACES}
CITIES.update({"bangalore": "bengaluru", "new delhi": "delhi", "calcutta": "kolkata", "bombay": "mumbai"})
FACILITY = re.compile(r"\b(?:hospitals?|clinics?|doctors?|practices?)\b", re.I)
LOCATION = re.compile(r"\b(?:near|around|in)\s+(.+)$", re.I)
SEEK = re.compile(r"\b(?:find|show|list|search|look(?:ing)? for|where)\b", re.I)
PRIVATE_LOCATION = re.compile(r"\b(?:me|my location|my home|here|current location|nearby)\b", re.I)
EMERGENCY_SERVICE = re.compile(r"\b(?:emergency services?|emergency departments?|emergency room)\b", re.I)


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=160)
    latitude: float | None = Field(default=None, ge=6, le=38)
    longitude: float | None = Field(default=None, ge=68, le=98)
    live: bool = False
    radius_km: float | None = Field(default=None, ge=.5, le=20)
    kind: str | None = Field(default=None, pattern=r"^(hospital|clinic|doctor)$")
    specialty: str | None = Field(default=None, max_length=40)
    directory_query: str | None = Field(default=None, max_length=80, pattern=r"^[\p{L}\p{M}\p{N} .,&'-]+$")


def requested(text):
    specialty = specialty_for(text)
    # Preserve the existing registered search and explicit public city-centre workflow.
    city_workflow = (area_for(text) in CITIES and not specialty and
                     re.search(r"\b(?:find (?:a |my )?doctor|public(?:ly)? listed|public directory)\b", text, re.I))
    return bool(SEEK.search(text) and (FACILITY.search(text) or specialty)
                and re.search(r"\b(?:near|nearby|around|within|location|in)\b", text, re.I)
                and not city_workflow and not re.search(r"\b(?:registered|ezcare)\b", text, re.I))


def specialty_for(text):
    return next((name for name, term in SPECIALTY.items() if re.search(rf"\b(?:{term})\b", text, re.I)), None)


def area_for(text):
    match = LOCATION.search(text)
    value = match[1] if match else text if not (FACILITY.search(text) or specialty_for(text)) else ""
    value = re.split(r"\s+(?:with|within|that (?:has|have)|open)\b", value, maxsplit=1, flags=re.I)[0]
    return " ".join(value.strip(" ?.!,").casefold().split())


async def search_words(query):
    text = query.text
    radius_match = re.search(r"\b(\d{1,2}(?:\.\d+)?)\s*(?:km|kilomet(?:er|re)s?)\b", text, re.I)
    radius = float(radius_match[1]) if radius_match else query.radius_km or 5
    if not .5 <= radius <= 20:
        raise ValueError("Choose a distance from 0.5 to 20 km.")
    specialty = query.specialty or specialty_for(text)
    explicit = FACILITY.search(text)
    kind = query.kind or ("doctor" if specialty and not explicit else None)
    if not kind and explicit:
        kind = next((name for name in ("hospital", "clinic", "doctor") if explicit[0].lower().startswith(name)), None)
    kinds = (kind,) if kind else ("hospital", "clinic")
    area = area_for(text)
    city = CITIES.get(area)
    origin = None
    label = PLACES[city][0] if city else ""
    coordinates = query.latitude, query.longitude
    if any(value is not None for value in coordinates):
        if any(value is None for value in coordinates):
            raise ValueError("Location requires both coordinates.")
        origin, label = coordinates, "Device location · local map only"
        city = None
    elif PRIVATE_LOCATION.search(area) or not area:
        raise ValueError("Enter a public locality, such as Whitefield, Bengaluru, or use the device location button in Find care.")
    elif not city:
        locality, _, district = area.partition(",")
        district = CITIES.get(district.strip())
        if not re.fullmatch(r"[\w .'-]{2,60}", locality, re.UNICODE):
            raise ValueError("Enter the public locality name and optionally its city.")
        receipt = config.OSM
        try:
            directory = await asyncio.to_thread(cached_map, receipt, receipt.stat().st_mtime_ns)
            origin = await asyncio.to_thread(directory.locality, locality, PLACES[district][1:] if district else None)
        except (OSError, ValueError, KeyError):
            pass
        if not origin:
            raise ValueError("I couldn’t resolve that locality in the installed map. Include its city, choose another public area, or use device location.")
        label = f"{locality.title()} · estimated from the local map"
    preferences = Preferences(place=city, latitude=origin[0] if origin else None,
                              longitude=origin[1] if origin else None, radius_km=radius,
                              kinds=kinds, specialty=specialty, directory_query=query.directory_query,
                              live=query.live and not origin and not sensitive(text))
    result = await search(preferences)
    result["area"] = label
    result["radius_km"] = radius
    if EMERGENCY_SERVICE.search(text):
        result["notice"] = ("The map cannot verify emergency department availability. Confirm directly with the facility. "
                            "For immediate emergency assistance in India, call 112.")
    elif specialty and not result["listings"]:
        result["notice"] = "The local directory has no matching specialty tags here. Try a wider radius or the registered EzCare directory."
    return result
