"""Local LOINC and RxNorm lookup from Core's activated terminology projection."""

import json
from functools import lru_cache

from .. import config
from ..sources import file_hash, readonly

PIN = "d42fc36250668eafc1bb51867d2907e7b2f920986b95063ba7d242f495d24d9a"


@lru_cache(maxsize=4)
def verified(path, stamp, receipt_bytes):
    receipt = json.loads(receipt_bytes)
    if receipt["authorization"] != PIN or file_hash(path) != receipt["sha256"]:
        raise ValueError("Terminology snapshot unavailable.")
    return receipt


def lookup(kind, text):
    home = config.KNOWLEDGE / "local-data/integrated-execution-001"
    path = home / "terminology.sqlite3"
    term = " ".join(text.casefold().split())
    try:
        receipt = verified(path, path.stat().st_mtime_ns, (home / "terminology.json").read_bytes())
        with readonly(path) as db:
            if kind == "laboratory":
                rows = db.execute(
                    "SELECT code,label FROM laboratory WHERE code=? OR search_name=? ORDER BY code LIMIT 8",
                    (term, term),
                ).fetchall()
                return {"title": text, "version": receipt["loinc_version"], "kind": kind,
                        "source": receipt["loinc_source"], "license": receipt["loinc_license"],
                        "candidates": [{"code": code, "name": name} for code, name in rows]}
            rows = db.execute("""
                SELECT concept,name,type FROM medication
                WHERE term=? OR name=? COLLATE NOCASE OR concept=?
                ORDER BY CASE WHEN type='IN' THEN 0 WHEN type='BN' THEN 1 ELSE 2 END,name LIMIT 6
            """, (term, term, term)).fetchall()
            return {"title": text, "version": receipt["rxnorm_version"], "kind": kind,
                    "source": "https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html",
                    "candidates": [{"code": code, "name": name, "type": tty} for code, name, tty in rows]}
    except (OSError, KeyError, ValueError):
        return None
