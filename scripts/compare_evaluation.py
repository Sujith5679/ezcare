"""Report title-judged retrieval scores and exact fictional OCR field errors."""

import argparse
import json
import math
import re
import statistics
from pathlib import Path

from backend.rag.retrieval import proof_path
from backend.sources import readonly
from scripts.evaluate import CASES


def score(run, catalog):
    queries = run.get("retrieval", [])
    judged = []
    unsupported = 0
    for record, (query, purpose, expected) in zip(queries, CASES, strict=bool(queries)):
        if (record["query"], record["purpose"]) != (query, purpose):
            raise ValueError("Evaluation cases changed.")
        if not expected:
            unsupported += bool(record["titles"])
            continue
        titles = {source["title"] for source in catalog if re.search(expected, source["title"], re.I)
                  and (purpose != "guideline" or "guideline" in source["kind"].casefold())}
        found = [title in titles for title in record["titles"]]
        ideal = min(len(titles), 3)
        judged.append({
            "query": query, "judged_relevant_titles": len(titles),
            "precision_at_3": sum(found) / 3,
            "recall_at_3": len(set(record["titles"]) & titles) / len(titles) if titles else None,
            "mrr_at_3": next((1 / rank for rank, relevant in enumerate(found, 1) if relevant), 0),
            "ndcg_at_3": sum(relevant / math.log2(rank + 1) for rank, relevant in enumerate(found, 1))
            / sum(1 / math.log2(rank + 1) for rank in range(1, ideal + 1)) if ideal else None,
        })
    result = {}
    if queries:
        fields = ("precision_at_3", "recall_at_3", "mrr_at_3", "ndcg_at_3")
        result["retrieval"] = {
            key: round(statistics.mean(values), 4) if (values := [item[key] for item in judged if item[key] is not None]) else None
            for key in fields
        }
        result["retrieval"].update(positive_queries=len(judged), unsupported_false_hits=unsupported,
                                   cold_seconds=queries[0]["seconds"],
                                   warm_median_seconds=round(statistics.median(row["seconds"] for row in queries[1:]), 4),
                                   citation_hashes_valid=sum(item["verified"] for item in queries),
                                   emitted_citations=sum(item["sources"] for item in queries),
                                   cases=judged)
    if pages := run.get("ocr"):
        result["ocr"] = {
            "mean_cer": round(statistics.mean(row["cer"] for row in pages), 4),
            "mean_wer": round(statistics.mean(row["wer"] for row in pages), 4),
            "correct_rows": sum(row["rows"] for row in pages),
            "correct_numeric_values": sum(row["values"] for row in pages),
            "correct_units": sum(row["units"] for row in pages),
            "expected_rows": sum(row["reference_rows"] for row in pages),
            "median_seconds": round(statistics.median(row["seconds"] for row in pages), 4),
            "cases": pages,
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="+", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with readonly(proof_path()) as db:
        catalog = [json.loads(row[0]) for row in db.execute("SELECT evidence FROM proof")]
    report = {
        "judgment": "Fixed topic-pattern judgments over unique titles in the portable approved evidence pool. "
                    "Citation accuracy here checks hash and source integrity. Clinical relevance and claim entailment were not judged.",
        "runs": {path.stem: score(json.loads(path.read_bytes()), catalog) for path in args.results},
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, run in report["runs"].items():
        print(name, json.dumps({key: {k: v for k, v in value.items() if k != "cases"} for key, value in run.items()}))


if __name__ == "__main__":
    main()
