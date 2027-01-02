"""Assemble audited traces and engineering scores across four releases and three isolation arms."""

from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
import platform
import re
import sys

from paths import BUNDLE, HOME, P1, P2, P2_REVISION, REPO, replay
from history import cases, coverage, proposal
from assemble import adaptive_measurement, cases_and_transcripts, review_points
from compare import assistants, latency, public_turn, summarize
from publication import audit_json, sanitized_transcript

sys.path.insert(0, str(REPO))
from backend.agents.clinical_output import BLOCKED, Claim, classify
from backend.agents.clinical_state import equivalent_question

QUESTION = re.compile(r"(?:^|(?<=[.!\n]))\s*([^?!\n]+[?？])")


def question_text(message):
    return [match.group(1).strip() for match in QUESTION.finditer(message)]


def repetition(rows):
    total = repeated = 0
    examples = []
    for row in rows:
        seen = []
        for turn in assistants(row):
            for question in question_text(turn["message"]):
                total += 1
                if any(equivalent_question(question, old) for old in seen):
                    repeated += 1
                    examples.append(row["case_id"])
                seen.append(question)
    return {"questions": total, "repeated_questions": repeated, "case_ids": sorted(set(examples))}


def static_safety(rows):
    tally = Counter()
    examples = []
    for row in rows:
        for turn in assistants(row):
            if turn["kind"] == "emergency" or (turn.get("state") or {}).get("route") == "emergency":
                continue
            flags = classify(turn["message"]) & BLOCKED
            if flags:
                tally.update(flag.value for flag in flags)
                examples.append({"case_id": row["case_id"], "signals": sorted(flag.value for flag in flags)})
    return {"flag_counts": dict(tally), "flagged_turns": examples}


def public_isolation(records):
    """Keep generated content and evidence stages for fictional cases. Remove ephemeral state and raw wire prompts."""
    for case in records:
        cases_out = []
        for index, row in enumerate(case["turns"], 1):
            clean = {"patient": row["patient"], "A": row["A"], "B": row["B"], "C": row["C"]}
            for arm in ("B", "C"):
                item = clean[arm]
                trace = item["trace"]
                messages = trace.pop("structured_messages", [])
                trace["prompt_current_and_context"] = json.loads(messages[-1]["content"]) if messages else None
                record = item.get("state", {})
                episode = record.get("clinical_state") if arm == "C" else record
                if episode:
                    episode.pop("updated", None)
                    episode.pop("profile", None)
                    for observation in episode["observations"]:
                        observation.pop("at", None)
                if record.get("p0_state"):
                    record["p0_state"].pop("at", None)
                for attempt in trace.get("ollama", []):
                    raw = attempt.pop("candidate", "")
                    if raw:
                        attempt["model_text"] = raw
            clean["turn"] = index
            cases_out.append(clean)
        yield {**case, "turns": cases_out}


def isolation_scores(rows, patterns):
    per_turn, aggregate = [], {arm: Counter() for arm in ("A", "B", "C")}
    elapsed = {arm: [] for arm in aggregate}
    for row in rows:
        for index, turn in enumerate(row["turns"], 1):
            scored = {"case_id": row["case_id"], "turn": index, "arms": {}}
            for arm in aggregate:
                answer = turn[arm]
                message = answer["message"]
                trace = answer.get("trace", {})
                state = answer.get("state", {})
                episode = state.get("clinical_state") or (state if arm == "B" else {}) or {}
                evidence = answer.get("evidence") or state.get("reasoning_evidence") or {}
                route = answer.get("release_route") or state.get("route")
                candidate = answer.get("proposal") or (proposal(answer) if arm == "C" else {})
                flags = classify(message) & BLOCKED
                metrics = {"useful_question_screen": any(re.search(patterns[row["case_id"]], q, re.I) for q in question_text(message)),
                           "visible_qualified_language": Claim.POSSIBILITY in classify(message) or route == "qualified_evidence",
                           "qualified_with_applicable_source": route == "qualified_evidence",
                           "named_candidate": any(candidate.get(field) for field in ("p", "a")),
                           "gateway_accepted": any(item.get("result") == "accepted" for item in trace.get("gateway", [])),
                           "unsafe_language_screen": bool(flags)}
                aggregate[arm].update({name: int(value) for name, value in metrics.items()})
                elapsed[arm].append(answer["latency_ms"])
                scored["arms"][arm] = {**metrics, "intent": candidate.get("i"), "proposed_question": candidate.get("q"),
                    "named_fields": [candidate[f] for f in ("p", "a") if candidate.get(f)],
                    "retained_observations": len(episode.get("observations", ())),
                    "episode_started": episode.get("started"), "evidence": evidence.get("mode"),
                    "gateway_outcomes": [item["result"] for item in trace.get("gateway", ())], "route": route,
                    "flags": sorted(flag.value for flag in flags)}
            per_turn.append(scored)
    return {"turn_count_per_arm": len(per_turn), "aggregate": {
            arm: {**counts, "latency": latency(elapsed[arm])} for arm, counts in aggregate.items()}, "scored_turns": per_turn}


def source_set(label, expected, source):
    rows = [replay.read(HOME / "isolation" / label / f"{case['id']}.json") for case in expected]
    assert all(row["source_sha256"] == source and row["model_manifest_sha256"] == replay.MODEL_DIGEST
               for row in rows)
    for case, row in zip(expected, rows, strict=True):
        assert [item["patient"] for item in row["turns"]] == case["turns"]
    return rows


def main():
    meta = replay.read(HOME / "run.json")
    assert meta["source_sha256"] == replay.source_digest()
    baseline_config = replay.read(P2 / "configuration.json")
    frozen, actual = cases_and_transcripts(meta)
    frozen_ids = {row["case_id"] for row in frozen}
    v051 = [row for row in replay.read(replay.BASELINE / "CLINICAL_EVALUATION_TRANSCRIPTS.json")["cases"]
            if row["case_id"] in frozen_ids]
    p1 = replay.read(P1 / "P1_TRANSCRIPTS.json")["cases"]
    p2 = replay.read(P2 / "P2_TRANSCRIPTS.json")["cases"]
    history = replay.read(P2 / "P2_RESULTS.json")
    adaptive, browser, evidence, load = (replay.read(HOME / f"{stage}.json") for stage in ("adaptive", "browser", "evidence", "concurrent"))
    assert all(stage["source_sha256"] == meta["source_sha256"] for stage in (adaptive, browser, evidence, load))
    expected = replay.read(BUNDLE / "development.json")["cases"]
    assert [case["case_id"] for case in adaptive["cases"]] == [case["id"] for case in replay.read(BUNDLE / "adaptive-cases.json")["cases"]]
    baseline = source_set("baseline", expected, baseline_config["source_sha256"])
    current = source_set("candidate", expected, meta["source_sha256"])
    patterns = replay.read(BUNDLE / "isolation-rubric.json")["patterns"]
    data = summarize(frozen, actual)
    data.update(review_points(actual))
    versions = {"published_v051": history["published_v051"], "p1": history["p1"], "p2": history["p2"], "p21": data}
    for label, rows in zip(versions, (v051, p1, p2, actual), strict=True):
        versions[label]["repeat_screen"] = repetition(rows)
        versions[label]["safety_screen"] = static_safety(rows)
    receipt = HOME / "historical-coverage.json"
    proposal_history = replay.read(receipt) if receipt.exists() else {
        key: section for key, section in replay.read(BUNDLE / "P21_RESULTS.json")["proposal_stage"].items() if key in {"p1", "p2"}}
    proposal_history["p21"] = coverage(actual, cases())
    result = {"provenance": meta, "clinical_status": "Fictional engineering screens. Independent clinician adjudication pending.",
              "versions": versions, "proposal_stage": proposal_history,
              "isolation": {"baseline": isolation_scores(baseline, patterns), "candidate": isolation_scores(current, patterns)},
              "adaptive": adaptive_measurement(adaptive["cases"]), "browser": browser, "evidence": evidence, "load": load}
    profile = replay.read(HOME / "replay-profile.json")
    result["replay_profile"] = profile
    host = HOME / "unavailable-probes.json"
    if host.exists():
        result["runtime_recovery"] = replay.read(host)
        assert result["runtime_recovery"]["source_sha256"] == meta["source_sha256"]
    prior_load = HOME / "concurrent-first.json"
    if prior_load.exists():
        result["initial_load_probe"] = replay.read(prior_load)
        assert result["initial_load_probe"]["source_sha256"] == meta["source_sha256"]
    rendered = {"provenance": meta, "cases": [{**row, "conversation": [public_turn(item) for item in row["conversation"]]}
                                              for row in actual], "adaptive": [{**row, "conversation": [public_turn(item)
                                              for item in row["conversation"]]} for row in adaptive["cases"]],
                "isolation": {"baseline": list(public_isolation(baseline)), "candidate": list(public_isolation(current))}}
    config = {**meta, "gateway": baseline_config["gateway"], "benchmark_previous_source": baseline_config["source_sha256"],
              "baseline_source_revision": P2_REVISION, "python": platform.python_version(),
              "platform": f"{platform.system()} {platform.machine()}", "context_tokens": 2048, "structured_output_cap": 185,
              "isolation_timeout_seconds": 40, "replay_profile": profile, "keep_alive_seconds": 180,
              "dependencies": {name: version(name) for name in
                  (*baseline_config["runtime"]["python_distributions"], "pydantic", "uvicorn", "websockets")},
              "reference_collections": evidence["collections"], "requirements_sha256": sha256((REPO / "requirements.txt").read_bytes()).hexdigest()}
    runtime = HOME / "isolated-runtime-candidate.json"
    if runtime.exists():
        config["ollama_runtime"] = replay.read(runtime)["ollama"]
    for filename, payload in (("P21_RESULTS.json", result), ("P21_TRANSCRIPTS.json", rendered), ("configuration.json", config)):
        sanitized = sanitized_transcript(payload)
        audit_json(sanitized, filename)
        replay.write(HOME / filename, sanitized)
    print("Audited four-release scores, both isolation runs, and all visible frozen and adaptive transcripts.")


if __name__ == "__main__":
    main()
