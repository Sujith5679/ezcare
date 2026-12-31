import asyncio
import json
import time
from functools import lru_cache
from urllib.robotparser import RobotFileParser

import httpx

from ... import config
from ...sources import canonical, digest
from ..privacy import can_send, sensitive
from .contracts import Listing, PLACES, Preferences
from .local_map import LocalMap
from .official_html import DIRECTORY, official_html_records
from .osm import osm_records
from .ranking import deduplicate, distance

USER_AGENT = "EzCare-Simple/0.1 (localhost, user-initiated healthcare directory lookup)"
TAGS = {"hospital": "hospital", "clinic": "clinic", "doctor": "doctor|doctors"}
official_link = {"title": "Delhi government hospital directory", "url": DIRECTORY}
ROBOTS = "https://health.delhi.gov.in/robots.txt"
DELHI_CACHED_SOURCES = {
    "https://dmnewdelhi.delhi.gov.in/public-utility/ram-manohar-lohia-hospital/",
    "https://www.vmmc-sjh.mohfw.gov.in/contact-us",
    "https://www.aangdaan.delhi.gov.in/site/hospitals/heart",
}
cache = {}
network = asyncio.Lock()
last_request = 0.0


@lru_cache(maxsize=4)
def cached_map(receipt, modified):
    return LocalMap(receipt)


async def read_url(client, url, *, params=None, limit, missing_allowed=False):
    global last_request
    # Single-process desktop usage, one outbound request at a time.
    await asyncio.sleep(max(0, 2 - (time.monotonic() - last_request)))
    if not can_send():
        raise ValueError("Online discovery is off. Showing the local directory where available.")
    last_request = time.monotonic()
    async with client.stream("GET", url, params=params) as result:
        if missing_allowed and result.status_code == 404:
            return b""
        result.raise_for_status()
        output = bytearray()
        async for block in result.aiter_bytes():
            output.extend(block)
            if len(output) > limit:
                raise ValueError("Public directory response was too large.")
    return bytes(output)


async def live_map(origin, radius, kinds):
    key = ("osm", origin, radius, kinds)
    async with network:
        if key in cache and cache[key][0] > time.monotonic():
            return cache[key][1], False
        # The only public coordinates sent are fixed, user-requested city centres.
        lat, lon = origin
        tags = "|".join(TAGS[kind] for kind in kinds)
        area = f"around:{int(radius * 1000)},{lat},{lon}"
        query = (f'[out:json][timeout:8];(nwr({area})["amenity"~"^({tags})$"]["name"];'
                 f'nwr({area})["healthcare"~"^({tags})$"]["name"];);out center 160;')
        async with httpx.AsyncClient(timeout=10, trust_env=False, headers={"User-Agent": USER_AGENT}) as client:
            payload = await read_url(client, config.OVERPASS, params={"data": query}, limit=2_000_000)
        rows = osm_records(payload, int(time.time()), limit=160)
        if len(cache) >= 64:
            cache.clear()
        cache[key] = (time.monotonic() + 900, rows)
        return rows, True


def cached_official(place):
    delhi = place in {"delhi", "connaught_place"}
    if not delhi and place not in {"bengaluru", "chennai", "vellore"}:
        return [], None
    try:
        if delhi:
            location = "workspace-redesign/delhi-directory.json"
            pin, field = "0aa49b5e5f8b0421ac947ab355c1ee45e4712c1e63a82350b3c2a04df0bd68dc", "rows"
        else:
            location = "integrated-execution-001/regional-directory.json"
            pin, field = "d42fc36250668eafc1bb51867d2907e7b2f920986b95063ba7d242f495d24d9a", "facts"
        value = json.loads((config.KNOWLEDGE / "local-data" / location).read_bytes())
        records = value[field]
        if value["authorization"] != pin or value["sha256"] != digest(canonical(records)):
            return [], None
        age = time.time()
        rows = [Listing.model_validate(row) for row in (records if delhi else records[place])]
        matches = [row for row in rows if all(
            s.origin == "official" and (not delhi or s.url in DELHI_CACHED_SOURCES)
            and 0 <= age - s.retrieved_at <= 180 * 86400 for s in row.sources
        )]
        return matches, "cached_official" if matches else None
    except (OSError, KeyError, ValueError, TypeError):
        return [], None


async def official(place, *, live):
    if place not in {"delhi", "connaught_place"} or not (config.LIVE and live):
        return cached_official(place)
    try:
        async with asyncio.timeout(14), network:
            key = ("official_delhi",)
            if key in cache and cache[key][0] > time.monotonic():
                return cache[key][1], "recent_official"
            async with httpx.AsyncClient(timeout=8, trust_env=False, headers={"User-Agent": USER_AGENT}) as client:
                robots = RobotFileParser(ROBOTS)
                policy = await read_url(client, ROBOTS, limit=128_000, missing_allowed=True)
                robots.parse(policy.decode("utf-8").splitlines())
                if not robots.can_fetch(USER_AGENT, DIRECTORY):
                    return cached_official(place)
                rows = official_html_records(await read_url(client, DIRECTORY, limit=2_000_000), int(time.time()))
            cache[key] = (time.monotonic() + 3600, rows)
            return rows, "live_official"
    except (TimeoutError, ValueError, httpx.HTTPError):
        return cached_official(place)


def listing(row, origin):
    km, map_url, directions = None, None, None
    if row.latitude is not None and row.longitude is not None:
        km = round(distance(origin, (row.latitude, row.longitude)), 2)
        map_url = f"https://www.openstreetmap.org/?mlat={row.latitude}&mlon={row.longitude}#map=17/{row.latitude}/{row.longitude}"
        directions = f"https://www.openstreetmap.org/directions?to={row.latitude}%2C{row.longitude}"
    return {**row.model_dump(mode="json"), "distance_km": km, "map_url": map_url,
            "directions_url": directions}


async def search(preferences: Preferences):
    from ..chat_progress import activity

    activity("discovery")
    origin = preferences.coordinates()
    if not origin:
        raise ValueError("Select a city or enter a pair of coordinates.")
    radius = preferences.radius_km or 5
    kinds = preferences.kinds or ("hospital", "clinic")
    query = (preferences.directory_query or "").casefold().split()

    def matches(row):
        return (row.kind in kinds
                and all(term in f"{row.name} {' '.join(row.aliases)} {row.address or ''}".casefold() for term in query)
                and (not preferences.specialty or preferences.specialty in row.specialties))

    rows, mode = [], "unavailable"
    public = preferences.live and not sensitive(preferences.directory_query or "") and can_send()
    if config.LIVE and public and preferences.latitude is None:
        try:
            async with asyncio.timeout(12):
                source_rows, fetched = await live_map(origin, radius, kinds)
                rows = [
                    row for row in source_rows if matches(row)
                    and row.latitude is not None and row.longitude is not None
                    and distance(origin, (row.latitude, row.longitude)) <= radius
                ]
            if rows:
                    mode = "live_openstreetmap" if fetched else "recent_openstreetmap"
        except (TimeoutError, httpx.HTTPError, ValueError, TypeError, KeyError):
            pass
    if not rows:
        try:
            receipt = config.OSM
            directory = await asyncio.to_thread(cached_map, receipt, receipt.stat().st_mtime_ns)
            updated = preferences.model_copy(update={"radius_km": radius, "kinds": kinds})
            rows = await asyncio.to_thread(directory.lookup, updated)
            mode = "cached_openstreetmap"
        except (OSError, ValueError, TypeError, KeyError):
            pass
    institutions, official_mode = [], None
    if "hospital" in kinds and preferences.place and preferences.latitude is None and not preferences.specialty:
        institution_rows, official_mode = await official(preferences.place, live=public)
        institutions = [listing(row, origin) for row in institution_rows if matches(row)][:8]
    ranked = sorted(deduplicate(rows), key=lambda row: (
        0 if query and " ".join(query) == row.name.casefold() else 1,
        distance(origin, (row.latitude, row.longitude)),
        -sum(bool(value) for value in (row.address, row.phone, row.website, row.opening_hours)),
        row.id,
    ))
    return {
        "mode": mode,
        "listings": [listing(row, origin) for row in ranked[:12]],
        "official": institutions,
        "official_mode": official_mode,
        "links": [official_link] if preferences.place in {"delhi", "connaught_place"} and "hospital" in kinds else [],
    }
