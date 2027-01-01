from pathlib import Path


BUNDLE = Path(__file__).resolve().parent.parent
REPO = BUNDLE.parents[1]
REPLAY = REPO / "data" / "clinical-evaluation-replay-v051"
