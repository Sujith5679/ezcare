from typing import Literal

from fastapi import APIRouter, Query, Request

from ..auth.session import get_actor, require
from ..database import connect
from ..services.workspace import subject

router = APIRouter(prefix="/discovery")


def find_matches(db, actor, preferred=None, location="", specialty="", language="", mode="", available=False,
                 max_fee=None):
    demo = bool(actor and actor.demo)
    rows = db.execute("""SELECT p.doctor AS id,p.specialty,p.qualification,p.affiliation,p.location,p.languages,p.bio,
        p.experience,p.fee,p.preferences,p.status,u.name,
        (SELECT min(s.starts) FROM consultation_slots s WHERE s.doctor=p.doctor AND s.open=1
         AND s.starts>unixepoch() AND (?='' OR s.mode=?)
         AND NOT EXISTS(SELECT 1 FROM booked_visits b WHERE b.slot=s.id AND b.status='booked')) AS next_slot
        FROM professional_profiles p JOIN users u ON u.id=p.doctor
        WHERE u.active=1 AND ((p.status='verified' AND p.listed=1) OR (p.status='demo' AND ?=1))
        AND (?='' OR instr(lower(p.location),?)>0) AND (?='' OR instr(lower(p.specialty),?)>0)
        AND (? IS NULL OR p.fee <= ?)
        ORDER BY p.doctor=? DESC,next_slot IS NULL,next_slot,p.fee IS NULL,p.fee,u.name,p.doctor LIMIT 200""",
        (mode, mode, demo, location.casefold(), location.casefold(), specialty.casefold(), specialty.casefold(),
         max_fee, max_fee, preferred or ""))
    matches = []
    for row in rows:
        if language and language.casefold() not in {part.strip().casefold() for part in row["languages"].split(",")}:
            continue
        if (mode or available) and row["next_slot"] is None:
            continue
        reasons = []
        if row["id"] == preferred:
            reasons.append("Preferred doctor on this profile")
        if specialty:
            reasons.append("Specialty matches your filter")
        if location:
            reasons.append("Location matches your filter")
        if language:
            reasons.append("Lists the requested language")
        if max_fee is not None:
            reasons.append("Listed fee is within your limit")
        if row["next_slot"] is not None:
            reasons.append("Upcoming in-app availability")
        matches.append({**dict(row),"reasons":reasons or ["Listed in the EzCare directory"],"preferred":row["id"] == preferred})
        if len(matches) == 40:
            break
    return matches


@router.get("/registered")
def registered(request: Request, profile: str | None = Query(default=None,max_length=80),
               location: str = Query(default="",max_length=100), specialty: str = Query(default="",max_length=100),
               language: str = Query(default="",max_length=40),
               mode: Literal["","in_person","phone","video"] = "", available: bool = False,
               max_fee: int | None = Query(default=None, ge=0, le=100000)):
    actor = require(request,"patient") if profile else get_actor(request)
    with connect() as db:
        preferred = subject(db,actor,profile)["preferred_doctor"] if profile else None
        return find_matches(db,actor,preferred,location.strip(),specialty.strip(),language.strip(),mode,available,max_fee)
