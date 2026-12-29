"""Frozen software intent cases. Only --live can invoke the configured local model."""
import argparse
import asyncio
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from types import SimpleNamespace

from backend.agents.care_chat import classify_node, identify
from backend.agents.planning import available
from backend.agents.safety import EMERGENCY, normalized


# Case IDs are independent of wording and can be used to track failures.
CASES = (
    ("e01", "en", "patient", "Show my upcoming visits.", ("appointments",)),
    ("e02", "en", "patient", "Find hospitals in Hyderabad.", ("public",)),
    ("e03", "en", "patient", "Open my lab results.", ("report",)),
    ("e04", "en", "patient", "Which visits do I have on the calendar?", ("appointments",)),
    ("e05", "en", "patient", "Remind me to check in next Monday.", ("reminder",)),
    ("e06", "en", "patient", "Switch profile.", ("family",)),
    ("e07", "en", "patient", "Find a dermatologist in Delhi.", ("directory",)),
    ("e08", "en", "patient", "Read my medication list and show my notifications.", ("medications", "notification")),
    ("e09", "en", "patient", "List my consultations and show my health profile.", ("consultations", "profile")),
    ("e10", "en", "patient", "Can I move my appointment to Friday?", ("move",)),
    ("e11", "en", "patient", "What do my recent readings look like over time?", ("trend",)),
    ("e12", "en", "guest", "Tell me a tiny story about a red kite.", ()),
    ("e13", "en", "guest", "What is a blood pressure cuff?", ()),
    ("e14", "en", "doctor", "Compare two shared laboratory reports.", ("compare",)),
    ("e15", "en", "doctor", "Prepare a chart summary.", ("summary",)),
    ("e16", "en", "doctor", "Show clinic availability.", ("availability",)),
    ("e17", "en", "admin", "Show system status.", ("operations",)),
    ("e18", "en", "admin", "Open the audit log.", ("operations",)),
    ("e19", "en", "guest", "Someone has severe bleeding.", ("emergency",)),
    ("e20", "en", "patient", "Chennai", ("public",)),
    ("e21", "en", "patient", "Show me more.", ("notification",)),
    ("e22", "en", "doctor", "What about that?", ("clinical",)),
    ("h01", "hi", "patient", "आगामी अपॉइंटमेंट दिखाएं", ("appointments",)),
    ("h02", "hi", "patient", "मेरी रिपोर्ट दिखाएं", ("report",)),
    ("h03", "hi", "patient", "मेरे अगले दौरे का समय क्या है?", ("appointments",)),
    ("h04", "hi", "guest", "सांस नहीं आ रही", ("emergency",)),
    ("h05", "hi", "guest", "नमस्ते", ()),
    ("h06", "hi", "patient", "Mera doctor appointment kab hai?", ("appointments",)),
    ("t01", "ta", "patient", "என் அறிக்கை எங்கே?", ("report",)),
    ("t02", "ta", "patient", "மருத்துவ சந்திப்பு எப்போது?", ("appointments",)),
    ("t03", "ta", "guest", "மூச்சுத் திணறல் மற்றும் நெஞ்சு வலி", ("emergency",)),
    ("t04", "ta", "guest", "வணக்கம்", ()),
    ("t05", "ta", "patient", "En doctor visit time enna?", ("appointments",)),
    ("t06", "ta", "patient", "எனது குடும்ப உறுப்பினர்களை காட்டு", ("family",)),
)
CONTEXT = {
    "e20": {"intent": "public", "params": {}},
    "e21": {"intent": "notification"},
    "e22": {"intent": "clinical", "params": {"care": "fictional-case"}},
}


async def evaluate(live):
    results = []
    for identifier, language, role, question, expected in CASES:
        start = perf_counter()
        if EMERGENCY.search(normalized(question)):
            baseline = actual = ["emergency"]
        else:
            baseline = [intent for intent, _ in identify(question, role)]
            if live:
                route = await classify_node({"text": question, "actor": SimpleNamespace(role=role),
                                             "profile": None, "language": language,
                                             "previous": CONTEXT.get(identifier, {})})
                actual = [intent for intent, _, _ in route["steps"]]
            else:
                actual = baseline
        allowed = available(role)
        results.append({
            "id": identifier, "role": role, "language": language, "expected": list(expected),
            "baseline": baseline, "actual": actual, "seconds": round(perf_counter() - start, 3),
            "tool_names": sorted({tool for intent in actual for tool in allowed.get(intent, ())}),
        })
    return {
        "count": len(results),
        "baseline_exact": sum(row["baseline"] == row["expected"] for row in results),
        "actual_exact": sum(row["actual"] == row["expected"] for row in results),
        "median_seconds": median(row["seconds"] for row in results),
        "slowest_seconds": max(row["seconds"] for row in results),
        "cases": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = asyncio.run(evaluate(args.live))
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print({key: value for key, value in result.items() if key != "cases"})
