"""Reuse the frozen 75-case and 151-turn ASGI protocol with a new private run directory."""

import os
from pathlib import Path
import re
import sys

BUNDLE = Path(__file__).resolve().parents[1]
REPO = BUNDLE.parents[2]
RUN = os.getenv("EZCARE_P2_RUN", "v06-p2-reasoning")
if not re.fullmatch(r"v06-p2-[a-z0-9-]+", RUN):
    raise ValueError("Choose a run directory beginning with v06-p2-.")
HOME = REPO / "data" / RUN
if HOME.resolve() != HOME:
    raise ValueError("Use a real directory under the ignored data directory.")

P1 = BUNDLE.parent / "p1-conversation"
sys.path.insert(0, str(P1 / "harness"))
import replay

replay.HOME = HOME
_snapshot = replay.snapshot


def snapshot(conversation):
    result = _snapshot(conversation)
    if not conversation:
        return result
    from backend.database import connect
    import json

    with connect() as db:
        row = db.execute("SELECT metadata FROM messages WHERE conversation=? AND role='assistant' ORDER BY id DESC LIMIT 1",
                         (conversation,)).fetchone()
    if row and (evidence := json.loads(row["metadata"]).get("_reasoning_evidence")):
        result["reasoning_evidence"] = evidence
    return result


replay.snapshot = snapshot


if __name__ == "__main__":
    os.environ["OLLAMA_PRIVATE_CONCURRENCY"] = "1"
    replay.main()
