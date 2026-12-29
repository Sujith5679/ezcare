"""Run a small frozen intent suite with deterministic or live hybrid routing."""
import argparse
import asyncio
import json
from pathlib import Path
from time import perf_counter

from backend.agents.care_chat import identify
from backend.agents.planning import WORKSPACE_HINT, available, propose
from backend.agents.safety import EMERGENCY, normalized


CASES = (
    ("en", "patient", "Show my upcoming appointments and list my notifications", ["appointments", "notification"]),
    ("en", "patient", "Give me a title for a fictional lighthouse story.", []),
    ("en", "patient", "When am I due back at the clinic?", ["appointments"]),
    ("en", "patient", "Show my family profiles", ["family"]),
    ("hi", "patient", "मेरी अगली डॉक्टर मुलाकात कब है?", ["appointments"]),
    ("ta", "patient", "எனது அடுத்த மருத்துவ சந்திப்பு எப்போது?", ["appointments"]),
    ("ta-Latn", "patient", "Enoda appointment eppo?", ["appointments"]),
    ("en", "doctor", "Show my clinical drafts", ["drafts"]),
    ("ta", "guest", "எனக்கு மூச்சு விட முடியவில்லை", ["emergency"]),
)


async def evaluate(live):
    outcomes = []
    for language, role, question, expected in CASES:
        started = perf_counter()
        if EMERGENCY.search(normalized(question)):
            baseline = ["emergency"]
        else:
            baseline = [intent for intent, _ in identify(question, role)]
        actual = baseline.copy()
        used = False
        if live and not actual and WORKSPACE_HINT.search(question):
            actual = [step.intent for step in await propose(question, role, {}, None)]
            used = True
        allowed = available(role)
        outcomes.append({"language": language, "input": question, "expected": expected, "baseline": baseline,
                         "actual": actual, "tools": sorted({tool for name in actual for tool in allowed.get(name, ())}),
                         "planner_attempted": used, "seconds": round(perf_counter() - started, 3)})
    return {"cases": outcomes,
            "baseline_exact": sum(item["expected"] == item["baseline"] for item in outcomes),
            "actual_exact": sum(item["expected"] == item["actual"] for item in outcomes),
            "count": len(outcomes)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    result = asyncio.run(evaluate(options.live))
    options.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({key: value for key, value in result.items() if key != "cases"})
