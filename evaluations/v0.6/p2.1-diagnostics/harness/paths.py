"""Use the immutable P2 replay helpers with a separate ignored run directory."""

import os
from pathlib import Path
import re
import sys
from time import sleep

BUNDLE = Path(__file__).resolve().parents[1]
P2 = BUNDLE.parent / "p2-reasoning"
P1 = BUNDLE.parent / "p1-conversation"
P2_REVISION = "5db09d6dd2528dbfea96c4ad814e3abd731d0e72"
REPO = BUNDLE.parents[2]
RUN = os.getenv("EZCARE_P21_RUN", "v06-p21-diagnostics")
if not re.fullmatch(r"v06-p21-[a-z0-9-]+", RUN):
    raise ValueError("Choose a run directory beginning with v06-p21-.")
HOME = REPO / "data" / RUN
if HOME.resolve() != HOME:
    raise ValueError("Use a real directory under ignored data storage.")

sys.path.insert(0, str(P2 / "harness"))
import replay_frozen

replay = replay_frozen.replay
replay_frozen.HOME = HOME
replay.HOME = HOME


def replay_profile():
    deadline = int(os.getenv("EZCARE_P21_REPLAY_DEADLINE", "40"))
    if not 40 <= deadline <= 75:
        raise ValueError("The isolated replay timeout must be between 40 and 75 seconds.")
    profile = {"deadline_seconds": deadline, "cooldown_after_provider_failure_seconds": 22}
    receipt = HOME / "replay-profile.json"
    if receipt.exists() and replay.read(receipt) != profile:
        raise ValueError("Use a new run directory after changing replay timing.")
    replay.write(receipt, profile)
    if deadline == 40:
        return None
    policy = HOME / "replay-gateway-policy.json"
    replay.write(policy, {"routes": {task: {"timeout_seconds": deadline} for task in ("clinical_conversation", "medical")}})
    return policy


if __name__ == "__main__":
    os.environ["OLLAMA_PRIVATE_CONCURRENCY"] = "1"
    submit = replay.submit
    authorize = replay.authorize_actor
    policy = replay_profile()

    def authorize_with_replay_profile(*args, **kwargs):
        if policy:
            from backend import config

            config.GATEWAY_POLICY = policy
        return authorize(*args, **kwargs)

    def submit_after_provider_recovery(*args, **kwargs):
        reply, conversation = submit(*args, **kwargs)
        if any(call.get("result") in {"PROVIDER_TIMEOUT", "PROVIDER_UNAVAILABLE"} for call in reply["trace"]["gateway"]):
            # Retain the measured failure. Give the existing Gateway circuit time to recover before the next turn.
            sleep(22)
        return reply, conversation

    replay.authorize_actor = authorize_with_replay_profile
    replay.submit = submit_after_provider_recovery
    replay.main()
