"""Census the known reference stores read-only and emit aggregate metadata."""
import argparse
import json
from collections import Counter
from pathlib import Path

from backend import config
from backend.sources import file_hash, readonly


def sqlite_counts(path):
    with readonly(path) as db:
        tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        counts = {}
        for table in ("passages", "vectors", "proof", "listings", "entries", "features", "facilities", "places", "directory",
                      "laboratory", "medication", "documents"):
            if table in tables:
                counts[table] = db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        integrity = db.execute("PRAGMA quick_check").fetchone()[0]
        return {"bytes": path.stat().st_size, "rows": counts, "quick_check": integrity}


def jsonl(path):
    fields, classifications, count, unique = Counter(), Counter(), 0, set()
    with path.open(encoding="utf-8-sig") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            fields.update(row.keys())
            classifications.update(str(row[k]) for k in ("task", "disposition", "training_clearance")
                                   if isinstance(row.get(k), str))
            unique.add(json.dumps(row, sort_keys=True, separators=(",", ":")))
            count += 1
    return {"bytes": path.stat().st_size, "rows": count, "exact_duplicates": count - len(unique),
            "fields": dict(fields), "classifications": dict(classifications), "sha256": file_hash(path)}


def jsonl_group(root):
    return {path.relative_to(root).as_posix(): jsonl(path) for path in sorted(root.rglob("*.jsonl"))}


def artifact_group(root):
    formats, keys, size, invalid = Counter(), Counter(), 0, 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        length = path.stat().st_size
        size += length
        formats[path.suffix or "untyped"] += 1
        if path.suffix == ".json" and length <= 2_000_000:
            try:
                value = json.loads(path.read_bytes())
            except (ValueError, UnicodeError):
                invalid += 1
                continue
            if isinstance(value, dict):
                keys.update(value.keys())
    return {"files": dict(formats), "bytes": size, "json_top_level_keys": dict(keys), "unreadable_sampled_json": invalid}


def core_registry(core):
    path = core / "data/registry/corpus.sqlite3"
    with readonly(path) as db:
        groups = [dict(zip(("source", "category", "status", "license", "publication", "registered",
                            "current_versions", "distinct_hashes"), row, strict=True)) for row in db.execute("""
            SELECT i.source,i.category,i.status,coalesce(v.license,''),coalesce(v.publication_type,''),
                   count(*),count(v.hash),count(DISTINCT v.content_hash)
            FROM items i LEFT JOIN versions v ON v.item=i.id AND v.hash=i.current_hash
            GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5
        """)]
        artifacts = {kind: {"records": count, "bytes": size} for kind, count, size in db.execute(
            "SELECT kind,count(*),sum(size) FROM artifacts GROUP BY kind")}
        totals = dict(db.execute("SELECT status,count(*) FROM items GROUP BY status"))
        paths = db.execute("SELECT DISTINCT i.source,i.category,v.record_path,v.raw_path FROM items i JOIN versions v "
                           "ON v.item=i.id AND v.hash=i.current_hash WHERE v.record_path IS NOT NULL").fetchall()
        unique = db.execute("SELECT count(DISTINCT v.content_hash) FROM items i JOIN versions v "
                            "ON v.item=i.id AND v.hash=i.current_hash").fetchone()[0]
        terminology = [list(row) for row in db.execute("SELECT source,category,records,relationships FROM terminology_releases")]
    current_roots = [core / "data", core / "data/corpus"]
    present, sample_keys = 0, Counter()
    groups_by_source = {}
    raw_stats = {}
    for source, category, relative, raw in paths:
        group = groups_by_source.setdefault((source, category), {"source": source, "category": category,
                                            "raw_paths": set(), "normalized_bytes": 0, "sampled": 0,
                                            "samples_with_sections": 0, "sample_privacy_flags": 0})
        matched = next((root / relative for root in current_roots if (root / relative).is_file()), None)
        if matched:
            present += 1
            group["normalized_bytes"] += matched.stat().st_size
            if group["sampled"] < 3 and matched.suffix == ".jsonl" and matched.resolve().is_relative_to(core):
                with matched.open(encoding="utf-8") as handle:
                    row = json.loads(handle.readline())
                    sample_keys.update(row.keys())
                group["sampled"] += 1
                group["samples_with_sections"] += bool(row.get("sections"))
                group["sample_privacy_flags"] += any("privacy" in str(flag).casefold() for flag in row.get("flags", []))
        if raw:
            group["raw_paths"].add(raw)
            if raw not in raw_stats:
                matched_raw = next((root / raw for root in current_roots if (root / raw).is_file()), None)
                raw_stats[raw] = matched_raw.stat().st_size if matched_raw else 0
    for group in groups_by_source.values():
        group["raw_bytes_shared_across_categories"] = sum(raw_stats[name] for name in group.pop("raw_paths"))
    return {"bytes": path.stat().st_size, "totals": totals, "groups": groups, "artifact_ledger": artifacts,
            "record_paths": len(paths), "resolved_under_recorded_roots": present,
            "current_distinct_content_hashes": unique, "sample_record_keys": dict(sample_keys),
            "terminology_release_ledger": terminology, "unique_present_raw_bytes": sum(raw_stats.values()),
            "source_storage_and_samples": sorted(groups_by_source.values(), key=lambda row: (row["source"], row["category"]))}


def build(workspace):
    core, model, gateway = [workspace / name for name in ("ezcare core", "ezcare model", "ezcare gateway")]
    asset_root = config.KNOWLEDGE
    registry = core_registry(core)
    indexes = {}
    for folder in ("local-data/pretraining-education", "local-data/pretraining-education-001",
                   "local-data/application-knowledge-002", "local-data/product-integration-001"):
        for db in sorted((core / folder).rglob("*.sqlite3")):
            indexes[db.relative_to(core).as_posix()] = sqlite_counts(db)
    receipt = json.loads((asset_root / config.ASSET_MANIFEST).read_bytes())
    attached = {path.relative_to(asset_root).as_posix(): sqlite_counts(path)
                for path in [asset_root / "proofs.sqlite3", *(asset_root / name for name in receipt["source_indexes"]),
                             *(asset_root / "local-data/integrated-execution-001").glob("*.sqlite3"),
                             *(asset_root / "local-data/pretraining-runtime/geofabrik-india").glob("*.sqlite3")]}
    with readonly(asset_root / "proofs.sqlite3") as db:
        proof = Counter()
        for (raw,) in db.execute("SELECT evidence FROM proof"):
            item = json.loads(raw)
            proof[(item["kind"], item["license"])] += 1
        documents = {generation: count for generation, count in db.execute(
            "SELECT generation,count(DISTINCT json_extract(evidence,'$.document')) FROM proof GROUP BY generation")}
    fixtures = core / "local-data/document-fixtures"
    source_receipt = json.loads((fixtures / "manifest.json").read_bytes())
    assert source_receipt["synthetic_only"]
    verified_fixtures = {name: {"sha256": expected, "bytes": (fixtures / name).stat().st_size}
                         for name, expected in source_receipt["sha256"].items() if file_hash(fixtures / name) == expected}
    review = core / "local-data/pretraining-runtime/training-review"
    return {
        "registry": registry, "core_indexes": indexes, "simple_indexes": attached,
        "simple_proofs": [{"kind": kind, "license": license_, "passages": n}
                          for (kind, license_), n in sorted(proof.items())],
        "simple_distinct_documents_by_generation": documents,
        "simple_asset_receipt": {"files": len(receipt["files"]),
                                "bytes": sum(row["bytes"] for row in receipt["files"].values())},
        "core_training_review": jsonl_group(review),
        "core_training_outcomes": [json.loads(path.read_bytes()) for path in sorted(review.glob("*/results.json"))],
        "core_eval": jsonl_group(core / "data/evaluation"),
        "core_runtime_eval": jsonl_group(core / "local-data/pretraining-runtime/evaluation"),
        "core_ocr_fixtures": verified_fixtures,
        "core_historical_stores": {name: artifact_group(core / name) for name in (
            "data/evaluation", "data/corpus/evaluation-e4", "data/corpus/review_required",
            "data/corpus/duplicate_reports", "data/corpus/patient-centric-e1", "data/corpus/structured-e2",
            "data/corpus/quality_reports", "local-data/data-expansion-001/staged",
        )},
        "core_expansion_outcome": json.loads((core / "local-data/data-expansion-001/results.json").read_bytes()),
        "model_eval": jsonl_group(model / "evaluation"),
        "model_example": jsonl_group(model / "preprocessing"),
        "gateway_fixture_code_files": sorted(path.relative_to(gateway).as_posix()
                                             for path in (gateway / "tests").rglob("*.py")),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True, help="Workspace containing the three read-only reference repositories.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(config.ROOT.resolve()):
        parser.error("Write the report under EzCare Simple.")
    report = build(args.workspace.resolve(strict=True))
    with output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"Audited {sum(report['registry']['totals'].values()):,} registry entries and {len(report['simple_indexes'])} installed indexes.")


if __name__ == "__main__":
    main()
