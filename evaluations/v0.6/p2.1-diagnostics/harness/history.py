"""Compare frozen published questions with proposals from optional private historical receipts."""

from collections import Counter
import json
import sys

from paths import HOME, REPO, replay

sys.path.insert(0, str(replay.ISOLATION / "harness"))
from protocol import questions


def proposal(turn):
    for attempt in turn["trace"]["ollama"]:
        if attempt["task"] == "clinical_conversation":
            try:
                value = json.loads(attempt.get("candidate", ""))
            except ValueError:
                continue
            if isinstance(value, dict):
                return value
    return {}


def coverage(receipts, cases):
    totals, counts = Counter(), Counter()
    per_case = []
    for row in receipts:
        case = cases[row["case_id"]]
        if case["category"] in {"emergency", "laboratory"}:
            continue
        expected = {item["dimension"] for item in case["expected_follow_up_questions"]}
        proposed, shown = set(), set()
        for turn in row["conversation"]:
            if turn["role"] != "assistant":
                continue
            shown.update(expected.intersection(questions(turn["message"])))
            if q := proposal(turn).get("q"):
                proposed.update(expected.intersection(questions(q)))
                counts["proposed_questions"] += 1
                counts["proposed_verbatim_in_display"] += q.strip().casefold() in turn["message"].casefold()
        row = {"case_id": row["case_id"], "proposed": sorted(proposed), "displayed": sorted(shown),
               "proposal_only": sorted(proposed - shown), "display_only": sorted(shown - proposed)}
        totals.update({key: len(value) for key, value in row.items() if key != "case_id"})
        per_case.append(row)
    return {"counts": dict(counts), "dimensions": dict(totals), "cases": per_case}


def cases():
    return {row["case_id"]: row for row in replay.read(replay.BASELINE / "CLINICAL_EVALUATION_CASES.json")["cases"]}


if __name__ == "__main__":
    results = {}
    for version, run in (("p1", "v06-p1-serial"), ("p2", "v06-p2-owner-review")):
        directory = REPO / "data" / run / "receipts"
        rows = [replay.read(path) for path in sorted(directory.glob("CLINICAL-*.json"))]
        if len(rows) != 75:
            raise SystemExit("The optional private archived receipts are unavailable. Use the audited aggregate in the review bundle.")
        results[version] = coverage(rows, cases())
    replay.write(HOME / "historical-coverage.json", results)
    print("Scored the proposal and display stages using the archived P1 and P2 measurements.")
