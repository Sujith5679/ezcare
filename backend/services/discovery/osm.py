"""OpenStreetMap record conversion retained from Core."""

import json
import re

from .contracts import Listing, Source, public_url


def clean(value, size=300):
    return " ".join(str(value).replace("\x00", "").split())[:size]


def osm_records(raw, retrieved_at, *, limit=64):
    body = json.loads(raw)
    if (
        not isinstance(body, dict)
        or body.get("remark")
        or not isinstance(body.get("elements"), list)
    ):
        raise ValueError("Incomplete Overpass response")
    rows = []
    for e in body["elements"][:limit]:
        if not isinstance(e, dict):
            continue
        t = e.get("tags", {})
        if not isinstance(t, dict):
            continue
        name = clean(t.get("name", ""))
        kind = {
            "hospital": "hospital",
            "clinic": "clinic",
            "doctors": "doctor",
            "doctor": "doctor",
        }.get(t.get("amenity")) or {
            "hospital": "hospital",
            "clinic": "clinic",
            "doctor": "doctor",
        }.get(t.get("healthcare"))
        if (
            not name
            or not kind
            or e.get("type") not in ("node", "way", "relation")
            or type(e.get("id")) is not int
            or e["id"] <= 0
        ):
            continue
        location = e if e["type"] == "node" else e.get("center", {})
        if not isinstance(location, dict):
            continue
        sid = f"osm:{e['type']}:{e['id']}"
        source = Source(
            id=sid,
            url=f"https://www.openstreetmap.org/{e['type']}/{e['id']}",
            retrieved_at=retrieved_at,
            origin="openstreetmap",
            attribution="© OpenStreetMap contributors",
            license="ODbL-1.0",
            license_url="https://www.openstreetmap.org/copyright",
            source_updated_at=body.get("osm3s", {}).get("timestamp_osm_base"),
        )
        address = (
            clean(
                t.get("addr:full")
                or ", ".join(
                    str(t[k])
                    for k in (
                        "addr:housenumber",
                        "addr:street",
                        "addr:suburb",
                        "addr:city",
                        "addr:postcode",
                    )
                    if t.get(k)
                ),
                700,
            )
            or None
        )
        specialty_aliases = {"pediatrics": "paediatrics", "orthopedics": "orthopaedics"}
        special = tuple(
            dict.fromkeys(
                specialty_aliases.get(s.strip().lower(), s.strip().lower())
                for s in str(t.get("healthcare:speciality", "")).split(";")
                if s.strip()
            )
        )[:12]
        langs = tuple(
            s.strip().lower() for s in str(t.get("language", "")).split(";") if s.strip()
        )[:12]
        # Generic fee/entry-charge tags do not establish consultation fees.
        fee = t.get("healthcare:consultation_fee:inr", "")
        fee = int(fee) if re.fullmatch(r"\d{1,5}", str(fee)) else None
        values = dict(
            name=name,
            address=address,
            latitude=location.get("lat"),
            longitude=location.get("lon"),
            phone=clean(t.get("contact:phone") or t.get("phone", ""), 120) or None,
            website=public_url(t.get("contact:website") or t.get("website")),
            specialties=special,
            languages=langs,
            consultation_fee_inr=fee,
            wheelchair=t.get("wheelchair")
            if t.get("wheelchair") in ("yes", "no", "limited")
            else None,
        )
        try:
            rows.append(
                Listing(
                    id=sid,
                    kind=kind,
                    sources=(source,),
                    field_sources={k: (sid,) for k, v in values.items() if v not in (None, ())},
                    uncertainty=(
                        "Community-mapped listing; identity, credentials, fees and current services are not independently verified.",
                        *(
                            (
                                "Doctor/practice listing; may describe a practice rather than an individual clinician.",
                            )
                            if kind == "doctor"
                            else ()
                        ),
                    ),
                    **values,
                )
            )
        except ValueError:
            continue
    return rows


