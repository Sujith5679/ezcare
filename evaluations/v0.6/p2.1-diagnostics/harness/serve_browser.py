"""Start the P2 browser fixture server against the isolated P2.1 run."""

import runpy
from paths import P2, replay_profile
import adaptive

PORT = 8798

if __name__ == "__main__":
    original = adaptive.isolated
    policy = replay_profile()

    def isolated_with_policy(stage):
        config, app = original(stage)
        if policy:
            config.GATEWAY_POLICY = policy
        return config, app

    adaptive.isolated = isolated_with_policy
    runpy.run_path(str(P2 / "harness" / "serve_browser.py"), run_name="__main__")
