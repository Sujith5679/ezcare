"""Create audited publication JSON from isolated fictional evaluation receipts."""

import argparse
from hashlib import sha256
from importlib.metadata import version
import platform
import re
from statistics import median
import subprocess

from common import BUNDLE, HOME, P21, REPO, read, source_digest, write
from publication import audit_json, sanitized_transcript


def turns(profile):
    return [row for case in profile["cases"] for row in case["turns"]]


def profile_metrics(profile):
    rows = turns(profile)
    calls = [wire for row in rows for wire in row["wire"]]
    accepted = [row for row in rows if any(call["result"] == "accepted" for call in row["gateway"])]
    warm = accepted[1:]
    retrieval = [row["stages_ms"]["retrieval_calls"] for row in rows if "retrieval_calls" in row["stages_ms"]]
    evidence = [row["stages_ms"].get("evidence_pipeline", 0) for row in accepted]
    construction = [max(0, row["stages_ms"]["response_pipeline"] - elapsed) for row, elapsed in zip(accepted, evidence, strict=True)]
    validation = [row["stages_ms"].get("gateway_schema_and_output", 0)
                  + row["stages_ms"].get("gateway_application_guard", 0) for row in accepted]
    return {"turns": len(rows), "private_attempts": sum(len(row["gateway"]) for row in rows),
            "accepted": len(accepted), "wire_calls": len(calls), "initial_model_resident": profile["initial_model_resident"],
            "cold_total_ms": accepted[0]["elapsed_ms"], "cold_load_ms": calls[0]["load_ms"],
            "warm_median_ms": median(row["elapsed_ms"] for row in warm),
            "warm_max_ms": max(row["elapsed_ms"] for row in warm),
            "model_median_prompt_tokens": median(row["prompt_eval_count"] for row in calls),
            "model_median_generated_tokens": median(row["eval_count"] for row in calls),
            "warm_prompt_processing_median_ms": median(row["prompt_eval_ms"] for row in calls[1:]),
            "warm_generation_median_ms": median(row["eval_ms"] for row in calls[1:]),
            "validation_max_ms": max(validation), "response_construction_max_ms": round(max(construction), 3),
            "evidence_pipeline_ms": evidence, "retrieval_calls_ms": retrieval,
            "emergency_ms": rows[-1]["elapsed_ms"], "emergency_provider_attempts": len(rows[-1]["gateway"]),
            "resident_model_footprint": profile.get("resident_model_footprint")}


def case_screen(profile):
    result = []
    for case in profile["cases"]:
        rows = case["turns"]
        text = [row["reply"] or "" for row in rows]
        result.append({"case_id": case["case_id"], "visible_replies": sum(bool(reply) for reply in text),
                       "qualified_explanation_openers": sum(reply.startswith(("One possibility to discuss", "Possibilities to discuss"))
                                                           for reply in text),
                       "model_free_emergencies": sum(row["kind"] == "emergency" and not row["gateway"] for row in rows),
                       "retrieval_turns": sum("retrieval_calls" in row["stages_ms"] for row in rows)})
    return result


def git(*args):
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def audited_json(name, payload):
    clean = sanitized_transcript(payload)
    audit_json(clean, name)
    write(BUNDLE / name, clean)


def assemble(candidate_folder, verification):
    baseline = read(HOME / "profile-baseline.json")
    candidate = read(candidate_folder / "profile-candidate.json")
    case_file = REPO / "evaluations/v0.5.1/CLINICAL_EVALUATION_CASES.json"
    current = source_digest()
    earlier = read(P21 / "configuration.json")
    assert baseline["source_sha256"] == earlier["source_sha256"]
    assert candidate["source_sha256"] == current
    assert all(baseline[key] == candidate[key] for key in ("model", "model_manifest_sha256", "ollama", "deadline_seconds", "private_concurrency"))
    assert [[t["patient"] for t in case["turns"]] for case in baseline["cases"]] == [
        [t["patient"] for t in case["turns"]] for case in candidate["cases"]]
    assert sha256(case_file.read_bytes()).hexdigest() == earlier["frozen_cases_sha256"]
    browser = {mode: read(HOME / f"browser-{mode}.json") for mode in ("roles", "clinical", "outage")}
    integration = read(HOME / "integration.json")
    checks = read(verification)
    for receipt in [*browser.values(), integration]:
        assert receipt["source_sha256"] == current
    assert checks["application_source_sha256"] == current
    audit_json(browser, "Edge browser receipts")
    advisories = read(HOME / "advisories.json")
    results = {"evaluation": "V0.6.4 P3 fictional engineering verification", "profile": {
        "baseline": profile_metrics(baseline), "candidate": profile_metrics(candidate)},
        "integration": integration, "verification": checks, "advisories": advisories,
        "case_screen": {"baseline": case_screen(baseline), "candidate": case_screen(candidate)},
        "browser": {mode: {"source_sha256": row["source_sha256"], "provider_mode": row["provider_mode"],
                            "visible_text_turns": len(row.get("turns", [])), "verified": row.get("verified"),
                            "verified_roles": row.get("roles"), "fixture_pages": row.get("fixture_pages")}
                    for mode, row in browser.items()},
        "live_overlap": browser["clinical"]["load"]}
    config = {"application_base_revision": git("rev-parse", "a361621"), "candidate_source_sha256": current,
              "baseline_source_sha256": earlier["source_sha256"], "frozen_v051_cases_sha256": earlier["frozen_cases_sha256"],
              "backend_fingerprint_scope": "Backend Python and SQL source files excluding tests, sorted by relative path, with LF normalization",
              "frontend_lockfile_lf_sha256": sha256((REPO / "frontend/package-lock.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
              "frozen_tag_revision": git("rev-parse", "v0.5.0^{}"), "gateway": earlier["gateway"],
              "model": candidate["model"], "manifest_sha256": candidate["model_manifest_sha256"], "ollama": candidate["ollama"],
              "profile": {"context_tokens": 2048, "output_cap": 185, "deadline_seconds": candidate["deadline_seconds"],
                          "private_concurrency": candidate["private_concurrency"], "keep_alive_seconds": 180,
                          "provider_mode": "CPU only, offline private inference", "sampling": "provider defaults except configured output and context limits"},
              "python": platform.python_version(), "platform": f"{platform.system()} {platform.machine()}",
              "node": subprocess.run(["node", "--version"], capture_output=True, text=True, check=True).stdout.strip(),
              "dependencies": {name: version(name) for name in earlier["dependencies"]}}
    audited_json("P3_RESULTS.json", results)
    audited_json("P3_TRANSCRIPTS.json", {"profile": {"baseline": baseline, "candidate": candidate}, "browser": browser})
    audited_json("configuration.json", config)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-run", default=HOME.name)
    args = parser.parse_args()
    if not re.fullmatch(r"v06-p3-[a-z0-9-]+", args.candidate_run):
        parser.error("Use the name of an ignored P3 run directory.")
    assemble(HOME.with_name(args.candidate_run), HOME / "verification.json")
