"""Run adaptive, browser and evidence probes through the existing evaluation utilities."""

import argparse
import asyncio

from paths import BUNDLE, HOME, P2, replay
import adaptive


def main(stage):
    if stage == "adaptive":
        adaptive.BUNDLE = BUNDLE
        adaptive.adaptive()
    elif stage == "load":
        adaptive.concurrent_load()
    elif stage == "browser":
        import browser_probe
        import browser

        browser_probe.BUNDLE = BUNDLE
        original_until = browser.until
        deadline = replay.read(HOME / "replay-profile.json")["deadline_seconds"]

        def until(check, label, seconds=45):
            return original_until(check, label, max(seconds, deadline + 20))

        browser.until = until
        browser_probe.until = until
        browser_probe.main()
    elif stage == "evidence":
        import evidence_probe

        fixtures = replay.read(P2 / "evidence-queries.json")
        replay.write(HOME / "evidence.json", {"source_sha256": replay.source_digest(),
                     "collections": evidence_probe.assets(), "queries": asyncio.run(evidence_probe.search(fixtures["queries"]))})
        print(f"Verified the evidence collection and ran {len(fixtures['queries'])} existing search queries.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("adaptive", "load", "browser", "evidence"))
    main(parser.parse_args().stage)
