"""Incremental index of individually reviewed, permission-eligible normalized Core records."""

import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from backend import config
from backend.agents.safety import CONTROL, IDENTIFIERS
from backend.rag.retrieval import ARCHIVE, BOOK, LICENSES, MODEL_LOCK, active, embed, source_raw
from backend.sources import digest, readonly

SCHEMA = """
CREATE TABLE IF NOT EXISTS passages (
    id TEXT PRIMARY KEY, document TEXT NOT NULL, record TEXT NOT NULL,
    vector BLOB NOT NULL CHECK(length(vector)=1536)
);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(id UNINDEXED,title,body);
"""
SECTION = re.compile(r"^(?:abstract\b|background\b|introduction\b|overview\b|definition\b)", re.I)
HOLD = re.compile(
    r"\b(?:case report|patient presented|trial registration|retracted|dosage|prescri\w*|"
    r"inoculat\w*|viral engineering)\b|\d\s*(?:mg|mcg|ml)\b", re.I
)


def inherited_vectors():
    vectors = {}
    for specification, book in [(ARCHIVE, False), (BOOK, True)]:
        try:
            path, _ = active(specification, book=book)
        except FileNotFoundError:
            continue
        with readonly(path) as db:
            table, column, fingerprint = ("vectors", "packet", "text_sha256") if book else (
                "passages", "record", "span_sha256"
            )
            for raw, vector in db.execute(f"SELECT {column},vector FROM {table}"):
                vectors[json.loads(raw)[fingerprint]] = vector
    return vectors


def ingest(manifest):
    records = json.loads(manifest.read_bytes())
    if not isinstance(records, list) or not 1 <= len(records) <= 50:
        raise ValueError("Provide 1–50 normalized records with owner-reviewed local display rights.")
    home = (config.DATA / "knowledge").resolve()
    if not home.is_relative_to(config.ROOT.resolve()):
        raise ValueError("The knowledge index output must stay inside EzCare Simple.")
    home.mkdir(parents=True, exist_ok=True)
    output = home / "approved-local.sqlite3"
    if not output.resolve().is_relative_to(home):
        raise ValueError("Index output must stay inside the local knowledge directory.")
    added, reused = 0, 0
    vectors = inherited_vectors()
    with closing(sqlite3.connect(output, timeout=15)) as db:
        db.executescript(SCHEMA)
        with db, MODEL_LOCK:
            db.execute("BEGIN IMMEDIATE")
            for entry in records:
                if (not {"path", "sha256", "local_display_approved"} <= set(entry)
                        or set(entry) - {"path", "sha256", "local_display_approved", "storage"}
                        or entry["local_display_approved"] is not True):
                    raise ValueError("Every manifest entry needs explicit local display approval and a source hash.")
                storage = entry.get("storage", "simple")
                source = source_raw(entry["path"], entry["sha256"], storage)
                if (source["source_review"] != "scope_and_rights_checked" or source["processing_status"] != "normalized"
                        or source["language"] != "en" or source["license_id"] not in LICENSES
                        or source["license_url"] != LICENSES[source["license_id"]]
                        or not source["source_url"].startswith("https://")
                        or any(source.get(state) not in {"unknown", "none", "not_flagged_by_access_service"}
                               for state in ("retraction_status", "correction_status", "expression_of_concern_status"))):
                    raise ValueError("A manifest source does not meet the eligible local display scope.")
                old = db.execute("SELECT id,record,vector FROM passages WHERE document=?",
                                 (source["document_id"],)).fetchall()
                for key, raw, vector in old:
                    parsed = json.loads(raw)
                    vectors.setdefault(parsed["span_sha256"], vector)
                    if parsed["version"] != entry["sha256"]:
                        db.execute("DELETE FROM fts WHERE id=?", (key,))
                        db.execute("DELETE FROM passages WHERE id=?", (key,))
                for section, part in enumerate(source["sections"]):
                    if not SECTION.search(part["heading"]):
                        continue
                    for ordinal, paragraph in enumerate(re.split(r"\n\s*\n", part["text"])[:100]):
                        body = " ".join(paragraph.split())
                        if not 110 <= len(body) <= 1250 or any(pattern.search(body) for pattern in (CONTROL, IDENTIFIERS, HOLD)):
                            continue
                        span = digest(body.encode())
                        key = digest(f'{source["document_id"]}:{section}:{ordinal}:{span}'.encode())
                        if db.execute("SELECT 1 FROM passages WHERE id=?", (key,)).fetchone():
                            continue
                        if added + reused >= 200:
                            raise ValueError("Batch contains more than 200 new passages; split the manifest.")
                        item = {field: source[field] for field in (
                            "attribution", "document_id", "license_id", "license_url", "publication_type",
                            "publisher", "source_url", "title",
                        )}
                        item.update(path=entry["path"], source_storage=storage,
                                    file_sha256=entry["sha256"], version=entry["sha256"],
                                    locator=[section, ordinal, "paragraphs"], span_sha256=span, text=body,
                                    section=f'{part["heading"]} · passage {ordinal + 1}')
                        vector = vectors.get(span)
                        if vector is None:
                            vector = embed(body, passage=True).astype("<f4").tobytes()
                            vectors[span] = vector
                            added += 1
                        else:
                            reused += 1
                        db.execute("INSERT INTO passages VALUES(?,?,?,?)",
                                   (key, source["document_id"], json.dumps(item), vector))
                        db.execute("INSERT INTO fts VALUES(?,?,?)", (key, item["title"], body))
    return added, reused


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    added, reused = ingest(args.manifest)
    print(f"New local vectors: {added}. Reused vectors: {reused}.")


if __name__ == "__main__":
    main()
