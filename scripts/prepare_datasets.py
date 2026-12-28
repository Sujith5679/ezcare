"""Offline preparation with source lineage, explicit operation rights and held-out isolation."""
import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qsl, urlencode, urlsplit

from backend import config
from backend.agents.safety import IDENTIFIERS
from backend.sources import digest, file_hash

TASKS = {
    "continued_pretraining", "supervised_fine_tuning", "instruction_following", "medical_qa",
    "medical_terminology", "agentic_tool_calling", "report_understanding", "safety_uncertainty", "rag_retrieval",
}
OPERATIONS = {"training", "evaluation", "retrieval"}
PRIVATE = re.compile(r"\b(?:medical record number|mrn|aadhaar|patient id|date of birth|national id)\s*[:#-]?\s*\S+", re.I)
TERM_PATTERN = re.compile(r"\b(?:hba1c|a1c|egfr|uacr)\b", re.I)
TERMS = {"a1c": "hemoglobin A1C", "hba1c": "hemoglobin A1C",
         "egfr": "estimated glomerular filtration rate", "uacr": "urine albumin-to-creatinine ratio"}
MAX_ROWS = 1200
MAX_BYTES = 48_000_000


def source_alias(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        url = urlsplit(value)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password
                or url.port not in {None, 80, 443}):
            return None
        pairs = sorted((key, value) for key, value in parse_qsl(url.query, keep_blank_values=True, max_num_fields=64)
                       if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"})
    except ValueError:
        return None
    query = "?" + urlencode(pairs) if pairs else ""
    return url.hostname.rstrip(".") + (url.path.rstrip("/") or "/") + query


def normalized(text):
    if not isinstance(text, str):
        raise ValueError("A text field must contain a string.")
    text = unicodedata.normalize("NFC", text)
    if any(unicodedata.category(char) in {"Cc", "Cf"} and char not in "\r\n\t" for char in text):
        raise ValueError("Unexpected control characters.")
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())


def read_source(path):
    if path.suffix == ".jsonl":
        with path.open(encoding="utf-8-sig") as handle:
            for number, line in enumerate(handle, 1):
                if line.strip():
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError("Expected a JSON object on each nonempty input line.")
                    yield number, row
        return
    if path.suffix == ".txt":
        yield 1, {"text": path.read_text(encoding="utf-8-sig")}
        return
    if path.suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path, strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 24:
            raise ValueError("Encrypted PDF or page limit.")
        root = reader.trailer["/Root"]
        if any(key in root for key in ("/OpenAction", "/AA", "/AcroForm", "/Names")):
            raise ValueError("An active PDF requires separate read-only extraction.")
        if any("/AA" in page or "/Annots" in page for page in reader.pages):
            raise ValueError("PDF page actions or annotations require separate review.")
        yield 1, {"text": "\n".join(page.extract_text() or "" for page in reader.pages)}
        return
    raise ValueError("Supported input formats are static PDF, UTF-8 text and JSONL.")


def safe_path(root, source):
    path = (root / source).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Source must be an existing file inside the raw data directory.")
    return path


def held_rows(path):
    if path.suffix != ".jsonl":
        yield 1, None
        return
    with path.open("rb") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                yield number, None


def source_records(manifest, root):
    packets = manifest["sources"]
    if manifest["version"] != 1 or not isinstance(packets, list) or len(packets) > 64:
        raise ValueError("Use a version 1 manifest with at most 64 source entries.")
    seen_ids, scanned_bytes, count = set(), 0, 0
    candidates, quarantine = [], []
    for source in packets:
        required = ("id", "family", "path", "sha256", "license", "license_url", "review_ref", "task", "operation")
        if not all(isinstance(source.get(field), str) and source[field].strip() for field in required):
            raise ValueError("Each source requires identifiers, rights, exact version and review metadata.")
        if (source["id"] in seen_ids or source["task"] not in TASKS or source["operation"] not in OPERATIONS
                or not re.fullmatch(r"[0-9a-f]{64}", source["sha256"])):
            raise ValueError("Duplicate source ID, invalid checksum, task or operation.")
        seen_ids.add(source["id"])
        path = safe_path(root, source["path"])
        scanned_bytes += path.stat().st_size
        if scanned_bytes > MAX_BYTES or file_hash(path) != source["sha256"]:
            raise ValueError("Source hash mismatch or preparation byte limit.")
        source_info = {key: source[key] for key in required if key != "path"}
        alias = source_alias(source.get("source_url"))
        if source.get("source_url") and not alias:
            raise ValueError("A source URL must be a valid web reference without credentials.")
        if alias:
            source_info["source_url"] = source["source_url"]
        grants = source.get("permissions", {})
        permitted = isinstance(grants, dict) and grants.get(source["operation"]) == "approved"
        cleared = (permitted and source.get("privacy") == "reviewed_clear"
                   and source.get("quality") == "reviewed"
                   and source.get("clinical_review") in {"reviewed", "synthetic_nonclinical"}
                   and source["license"].casefold() not in {"unknown", "restricted", "unreviewed", "all rights reserved"})
        try:
            source_rows = read_source(path) if cleared else held_rows(path)
            for number, row in source_rows:
                count += 1
                if count > MAX_ROWS:
                    raise OverflowError("Preparation exceeds the 1,200-record limit.")
                ident = f'{source["id"]}:{number}'
                if not cleared:
                    quarantine.append({"id": ident, "source_id": source["id"], "reason": "rights_or_review_hold"})
                    continue
                fields = {"text": normalized(row["text"])} if "text" in row else {
                    "prompt": normalized(row.get("prompt", row.get("question", ""))),
                    "response": normalized(row.get("response", row.get("answer", ""))),
                }
                text = "\n".join(fields.values())
                instruction_needed = source["operation"] == "training" and source["task"] != "continued_pretraining"
                if ((instruction_needed and "text" in fields) or not all(fields.values())
                        or len(text) > 24_000 or len(text.split()) < 3):
                    quarantine.append({"id": ident, "source_id": source["id"], "reason": "shape_or_quality"})
                    continue
                if IDENTIFIERS.search(text) or PRIVATE.search(text):
                    quarantine.append({"id": ident, "source_id": source["id"], "reason": "privacy_signal"})
                    continue
                candidates.append({"id": ident, "source": source_info, **fields, "_content": text,
                                   "terms": sorted({TERMS[m.group(0).casefold()] for m in TERM_PATTERN.finditer(text)})})
        except (ValueError, TypeError, KeyError, OSError):
            raise ValueError(f'Could not prepare source {source["id"]}. Check its file and format.') from None
    return candidates, quarantine, count


def lexical(text):
    words = re.findall(r"[^\W_]+(?:[.\-/][^\W_]+)*", text.casefold(), flags=re.UNICODE)
    return frozenset(tuple(words[i:i + 4]) for i in range(max(0, len(words) - 3)))


def split_records(rows, frozen):
    parents = list(range(len(rows)))
    aliases, pool, shingles = {}, defaultdict(list), []

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    def join(left, right):
        parents[root(right)] = root(left)

    for index, row in enumerate(rows):
        fingerprints = [("family", row["source"]["family"]), ("source", row["source"]["sha256"]),
                        ("normalized", digest(row["_content"].casefold().encode()))]
        if alias := source_alias(row["source"].get("source_url")):
            fingerprints.append(("reference", alias))
        # Compare prompts independently so paraphrased answer labels cannot cross partitions.
        if "prompt" in row:
            fingerprints.append(("prompt", digest(row["prompt"].casefold().encode())))
        for key in fingerprints:
            join(index, aliases.setdefault(key, index))
        sequence = lexical(row.get("prompt", row["_content"]))
        nearby = Counter(other for part in sequence for other in pool[part])
        for other, overlap in nearby.items():
            combined = len(sequence) + len(shingles[other]) - overlap
            if overlap >= 3 and overlap * 5 >= combined * 4:
                join(index, other)
        for part in sequence:
            pool[part].append(index)
        shingles.append(sequence)
    groups = defaultdict(list)
    for index, row in enumerate(rows):
        groups[root(index)].append(row)
    exported = {name: [] for name in ("train", "validation", "held_out", "retrieval")}
    stats = Counter()
    for group in groups.values():
        families = sorted({row["source"]["family"] for row in group})
        group_id = digest(json.dumps(families, separators=(",", ":")).encode())
        held = any(row["source"]["operation"] == "evaluation" for row in group) or bool(frozen.intersection(families))
        bucket = int(group_id[:8], 16) % 10
        seen = set()
        for row in sorted(group, key=lambda row: (row["source"]["operation"] != "evaluation", row["id"])):
            operation = row["source"]["operation"]
            if held and operation != "evaluation":
                stats["excluded_near_or_held_out"] += 1
                continue
            body = row.pop("_content")
            key = (operation, digest(body.casefold().encode()))
            if key in seen:
                stats["exact_duplicates"] += 1
                continue
            seen.add(key)
            split = {"evaluation": "held_out", "retrieval": "retrieval"}.get(operation)
            if split is None:
                split = "validation" if bucket >= 8 else "train"
            exported[split].append({**row, "family_sha256": group_id, "normalized_sha256": key[1]})
    return exported, dict(stats), len(groups)


def prepare(manifest, root, frozen, tokenizer=None):
    rows, quarantine, count = source_records(manifest, root.resolve(strict=True))
    held = set(frozen) | {source["family"] for source in manifest["sources"] if source["operation"] == "evaluation"}
    output, excluded, families = split_records(rows, held)
    token_lengths = Counter()
    for split, examples in output.items():
        for row in examples:
            body = row.get("text") or row["prompt"] + "\n" + row["response"]
            token_lengths[split] += len(tokenizer.encode(body, add_special_tokens=False).ids) if tokenizer else len(body.split())
    report = {"rows_read": count, "partitions": {key: len(value) for key, value in output.items()},
              "quarantine_reasons": dict(Counter(row["reason"] for row in quarantine)),
              "groups": families, "exclusions": excluded, "training_started": False,
              "token_counts": dict(token_lengths), "count_method": "local_tokenizer" if tokenizer else "whitespace_units"}
    output["quarantine"] = quarantine
    return report, output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--frozen-families", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path, help="An existing tokenizer.json file. No downloads.")
    args = parser.parse_args()
    base = config.DATA / "datasets"
    frozen = json.loads(args.frozen_families.read_bytes())
    if not isinstance(frozen, list) or any(not isinstance(value, str) or not value for value in frozen):
        parser.error("The frozen file must be a JSON array of source-family IDs.")
    manifest = json.loads(args.manifest.read_bytes())
    pins = {"manifest": file_hash(args.manifest), "frozen_families": file_hash(args.frozen_families),
            "tokenizer": file_hash(args.tokenizer) if args.tokenizer else None,
            "preparation_script": file_hash(Path(__file__))}
    version = digest(json.dumps(pins, sort_keys=True).encode())
    destination = base / "prepared" / version
    if destination.exists():
        parser.error(f"Dataset version already published at {destination}.")
    tokenizer = None
    if args.tokenizer:
        from tokenizers import Tokenizer

        tokenizer = Tokenizer.from_file(str(args.tokenizer))
    report, tables = prepare(manifest, base / "raw", frozen, tokenizer)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="prepare-", dir=destination.parent) as temporary:
        stage = Path(temporary) / "dataset"
        stage.mkdir()
        for name, records in tables.items():
            (stage / f"{name}.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records),
                                               encoding="utf-8")
        report["artifacts"] = {path.name: file_hash(path) for path in sorted(stage.glob("*.jsonl"))}
        report.update(version=version, inputs=pins)
        (stage / "manifest.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        stage.rename(destination)
    print(json.dumps({"dataset": destination.name, **report["partitions"], "quarantine": len(tables["quarantine"])}))


if __name__ == "__main__":
    main()
