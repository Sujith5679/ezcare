"""Compare the frozen replay with prior releases and prepare the audited transcript."""

from collections import Counter
from importlib.metadata import version
import platform
import re
import sys

from replay_frozen import BUNDLE, HOME, P1, REPO, replay

sys.path.insert(0, str(REPO))
from compare import assistants, latency, patient_turns, public_turn, summarize, token_distribution
from publication import audit_json, sanitized_transcript


def cases_and_transcripts(meta):
    frozen = replay.read(replay.BASELINE / "CLINICAL_EVALUATION_CASES.json")
    source = [case for case in frozen["cases"] if case["case_id"].startswith("CLINICAL-")]
    archived = {case["case_id"]: case for case in replay.read(replay.BASELINE / "CLINICAL_EVALUATION_TRANSCRIPTS.json")["cases"]}
    actual = []
    for frozen_case in source:
        key = frozen_case["case_id"]
        receipt = replay.read(HOME / "receipts" / f"{key}.json")
        assert receipt["source_sha256"] == meta["source_sha256"]
        assert patient_turns(receipt) == patient_turns(archived[key])
        assert len(assistants(receipt)) == len(assistants(archived[key]))
        actual.append(receipt)
    assert len(actual) == 75 and sum(len(assistants(case)) for case in actual) == 151
    return source, actual


def citations(case, title):
    return next((card for turn in assistants(case) for card in turn["cards"] if card.get("title") == title), None)


def review_points(actual):
    indexed = {item["case_id"]: item for item in actual}
    history = assistants(indexed["CLINICAL-040"])
    drug = assistants(indexed["CLINICAL-061"])
    lab = indexed["CLINICAL-072"]
    scopes = [item["case_id"] for item in actual if assistants(item)[0]["kind"] == "scope"]
    evidence = [turn["state"]["reasoning_evidence"] for item in actual for turn in assistants(item)
                if turn["state"].get("reasoning_evidence")]
    evidence_measured = [row for row in evidence if row["mode"] not in {"not_requested", "few_observations", "no_named_candidate"}]
    return {
        "frozen_chart_kinds": [turn["kind"] for turn in history],
        "frozen_chart_followup_route": history[-1]["state"].get("route"),
        "frozen_medication_questions": [turn["message"] for turn in drug],
        "frozen_potassium": {"literal_row": next((row for row in (citations(lab, "Extracted fields") or {}).get("rows", [])
                                                  if row[:2] == ["Potassium", "6.4"]), None),
                             "prompt_review_all_turns": all("promptly today" in turn["message"] for turn in assistants(lab)),
                             "adapter_attempts": sum(len(turn["trace"]["ollama"]) for turn in assistants(lab))},
        "opening_scope_cases": scopes,
        "emergency_adapter_attempts": sum(len(assistants(item)[0]["trace"]["ollama"]) for item in actual
                                          if item["category"] == "emergency"),
        "reasoning_evidence_modes": dict(Counter(row["mode"] for row in evidence)),
        "reasoning_evidence_elapsed": latency([row["elapsed_ms"] for row in evidence_measured]),
        "reasoning_evidence_turns": len(evidence_measured),
    }


def adaptive_measurement(cases):
    indexed = []
    for row in cases:
        replies = assistants(row)
        choices = row["choices"]
        script = {"hi": r"[\u0900-\u097f]", "ta": r"[\u0b80-\u0bff]"}.get(row["language"])
        latest = replies[-1]["state"].get("clinical_state") or {}
        indexed.append({
            "case_id": row["case_id"], "goal": row["goal"], "turns": len(replies), "language": row["language"],
            "intended_script_all_turns": all(re.search(script, reply["message"]) for reply in replies) if script else None,
            "branch_opportunities": len(choices), "questions_matched_distinct_branch": sum(choice["matched"] for choice in choices),
            "repeat_branch_attempts": sum(choice.get("repeated_dimension", False) for choice in choices),
            "responses_with_evidence": sum(reply["state"].get("route") == "qualified_evidence" for reply in replies),
            "linked_literal_answer": any(item.get("question_turn") for item in latest.get("observations", ())),
            "kinds": [reply["kind"] for reply in replies], "routes": [reply["state"].get("route") for reply in replies],
            "ollama_attempts": sum(len(reply["trace"]["ollama"]) for reply in replies),
            "latency_ms": [reply["latency_ms"] for reply in replies],
        })
    return {"cases": indexed, "turns": sum(item["turns"] for item in indexed),
            "matched": sum(item["questions_matched_distinct_branch"] for item in indexed),
            "opportunities": sum(item["branch_opportunities"] for item in indexed),
            "latency": latency([turn["latency_ms"] for row in cases for turn in assistants(row)])}


def export_case(case):
    return {**case, "conversation": [public_turn(turn) for turn in case["conversation"]]}


def paired_provider_timing(receipts):
    previous = {case["case_id"]: case for case in replay.read(P1 / "P1_TRANSCRIPTS.json")["cases"]}
    paired = []
    for case in receipts:
        for old, current in zip(assistants(previous[case["case_id"]]), assistants(case), strict=True):
            attempts = [turn["trace"]["ollama"] for turn in (old, current)]
            if all(len(rows) == 1 and rows[0]["completed"] and rows[0]["task"] == "clinical_conversation"
                   for rows in attempts):
                paired.append((attempts[0][0], attempts[1][0]))
    return {"matched_single_completed_semantic_turns": len(paired), **{
        name: {"adapter_latency": latency([row[index]["elapsed_ms"] for row in paired]),
               "input_tokens": token_distribution([row[index]["input_tokens"] for row in paired
                                                   if row[index].get("input_tokens") is not None]),
               "output_tokens": token_distribution([row[index]["output_tokens"] for row in paired
                                                    if row[index].get("output_tokens") is not None])}
        for index, name in enumerate(("p1", "p2"))}}


def main():
    meta = replay.read(HOME / "run.json")
    assert meta["source_sha256"] == replay.source_digest()
    frozen, receipts = cases_and_transcripts(meta)
    p1 = replay.read(P1 / "P1_RESULTS.json")
    adaptive, concurrency, browser, corpus = (replay.read(HOME / f"{file}.json") for file in
                                             ("adaptive", "concurrent", "browser", "evidence"))
    assert all(stage["source_sha256"] == meta["source_sha256"] for stage in (adaptive, concurrency, browser, corpus))
    expected = replay.read(BUNDLE / "adaptive-cases.json")["cases"]
    assert [row["id"] for row in expected] == [row["case_id"] for row in adaptive["cases"]]
    p2 = summarize(frozen, receipts)
    p2.update(review_points(receipts))
    results = {"provenance": meta, "status": "Fictional engineering evaluation. Independent clinician adjudication pending.",
               "published_v051": p1["published_v051"], "p1": p1["p1"], "p2": p2,
               "adaptive": adaptive_measurement(adaptive["cases"]), "concurrency": concurrency,
               "browser": browser, "evidence": corpus, "paired_provider_timing": paired_provider_timing(receipts)}
    transcripts = {"provenance": meta, "cases": [export_case(case) for case in receipts],
                   "adaptive": [export_case(case) for case in adaptive["cases"]]}
    for filename, output in (("P2_RESULTS.json", results), ("P2_TRANSCRIPTS.json", transcripts)):
        export = sanitized_transcript(output)
        audit_json(export, filename)
        replay.write(HOME / filename, export)
    p1_config = replay.read(P1 / "configuration.json")
    runtime = {"python": platform.python_version(), "platform": f"{platform.system()} {platform.machine()}",
               "python_distributions": {name: version(name) for name in p1_config["runtime"]["python_distribution_versions"]},
               "model_options": {"context_tokens": 2048, "structured_output_cap": 185, "keep_alive_seconds": 180,
                                 "medical_timeout_seconds": 40, "private_concurrency": 1}}
    config = {**meta, "gateway": p1_config["gateway"], "runtime": runtime,
              "reference_collections": corpus["collections"], "p1_application_base": p1_config["application_base"],
              "p1_application_source_sha256": p1_config["source_sha256"],
              "application_source": "Candidate backend Python and SQL source fingerprint, normalized to LF."}
    audit_json(config, "configuration.json")
    replay.write(HOME / "configuration.json", config)
    print("Audited the matched frozen replay, adaptive runs, overlap probe, browser and evidence comparison.")


if __name__ == "__main__":
    main()
