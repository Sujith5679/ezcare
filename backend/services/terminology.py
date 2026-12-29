"""Local LOINC and RxNorm lookup from Core's activated terminology projection."""

import json
import re
from functools import lru_cache

from .. import config
from ..sources import file_hash, readonly

PIN = "d42fc36250668eafc1bb51867d2907e7b2f920986b95063ba7d242f495d24d9a"
ALIASES = {
    "paracetamol": "acetaminophen", "पैरासिटामोल": "acetaminophen", "एसिटामिनोफेन": "acetaminophen",
    "பாராசிட்டமால்": "acetaminophen", "பாராசெட்டமால்": "acetaminophen",
}
BRAND = re.compile(r"\[([^\[\]]{2,60})\]\s*$")


@lru_cache(maxsize=4)
def verified(path, stamp, receipt_bytes):
    receipt = json.loads(receipt_bytes)
    if receipt["authorization"] != PIN or file_hash(path) != receipt["sha256"]:
        raise ValueError("Terminology snapshot unavailable.")
    return receipt


def lookup(kind, text):
    home = config.KNOWLEDGE / "local-data/integrated-execution-001"
    path = home / "terminology.sqlite3"
    term = " ".join(text.casefold().translate(str.maketrans({"®":"","™":"","–":"-"})).strip(" .?!").split())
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
                WHERE term IN (?,?) OR name=? COLLATE NOCASE OR concept=? OR instr(lower(name),?)>0
                GROUP BY concept,name,type ORDER BY CASE WHEN lower(name)=? OR concept=? THEN 0
                   WHEN type='IN' THEN 1 ELSE 2 END,name LIMIT 12
            """, (term,ALIASES.get(term,term),term,term,"["+term+"]",term,term)).fetchall()
            candidates = []
            for code, name, kind_ in rows:
                brand = BRAND.search(name)
                candidates.append({"code":code,"name":name,"type":kind_,
                                   "brand":brand[1] if brand else None,
                                   "printed_composition":name[:brand.start()].strip() if brand else name})
            alias = ALIASES.get(term)
            exact = [item for item in candidates if item["name"].casefold() in {term,alias} or item["code"] == term]
            return {"title": text, "version": receipt["rxnorm_version"], "kind": kind,
                    "source": "https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html",
                    "alias":ALIASES.get(term),"ambiguous":len(exact)!=1 and bool(candidates),
                    "candidates":candidates[:6]}
    except (OSError, KeyError, ValueError):
        return None
