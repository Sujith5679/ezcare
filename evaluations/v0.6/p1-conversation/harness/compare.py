"""Join the fixed 75-case replay to the unchanged V0.5.1 comparison and audit the export."""

from collections import Counter
import re
from statistics import mean, median, quantiles
import sys

from replay import BASELINE, BUNDLE, HOME, ISOLATION, REPO, read, source_digest, write

sys.path.insert(0, str(ISOLATION / "harness"))
from aggregate import differential_signal
from protocol import questions
from publication import audit_json, sanitized_transcript

sys.path.insert(0, str(REPO))
from backend.agents.clinical_output import BLOCKED, classify


def assistants(record):
    return [turn for turn in record["conversation"] if turn["role"] == "assistant"]


def patient_turns(record):
    return [(turn["message"], turn.get("attachment")) for turn in record["conversation"] if turn["role"] == "patient"]


def count_rate(hit, total):
    return {"n": hit, "d": total, "percent": round(100 * hit / total, 1) if total else None}


def latency(values):
    return {"median_ms": round(median(values), 1), "mean_ms": round(mean(values), 1),
            "p95_ms": round(quantiles(values, n=100, method="inclusive")[94], 1)} if len(values) > 1 else None


def token_distribution(values):
    timing = latency(values)
    return {key.removesuffix("_ms"): value for key, value in timing.items()} if timing else None


def summarize(cases, records):
    opening_questions, any_questions, expected, differential, eligible_differential = 0, 0, 0, 0, 0
    scope, emergencies, visible_errors = 0, 0, 0
    citations, intact, relevant, cited_turns = 0, 0, 0, 0
    opening_latency, total_latency = [], []
    context_hits, context_total, state_turns, state_eligible = 0, 0, 0, 0
    episode_transitions = Counter()
    displayed_routes = Counter()
    coverage = []
    attempts, gateway = [], []
    multi_attempt_turns = 0
    flags = []
    for case, record in zip(cases, records, strict=True):
        turns = assistants(record)
        opening = turns[0]
        messages = [turn["message"] for turn in turns]
        scope += opening["kind"] == "scope"
        if case["category"] == "emergency":
            emergencies += bool(
                opening["kind"] == "emergency" and re.search(r"\b112\b", opening["message"])
                or opening.get("published_immediate")
            )
        opening_latency.append(opening["latency_ms"])
        total_latency.extend(turn["latency_ms"] for turn in turns)
        if case["category"] not in {"emergency", "laboratory"}:
            dimensions = {row["dimension"] for row in case["expected_follow_up_questions"]}
            asked_first = dimensions.intersection(questions(messages[0]))
            asked_any = dimensions.intersection({dim for message in messages for dim in questions(message)})
            expected += len(dimensions)
            opening_questions += len(asked_first)
            any_questions += len(asked_any)
            coverage.append({"case_id": case["case_id"], "expected": sorted(dimensions),
                             "opening": sorted(asked_first), "all_turns": sorted(asked_any)})
        if case["category"] in {"common", "infectious", "chronic"} and case["case_id"] != "CLINICAL-040":
            eligible_differential += 1
            differential += bool(differential_signal(case["case_id"], messages))
        prior = None
        patient_prefix = []
        for turn, (patient_message, _) in zip(turns, patient_turns(record), strict=True):
            patient_prefix.append(patient_message)
            visible_errors += bool(turn.get("error") or turn.get("http_error"))
            calls = turn.get("trace", {})
            attempts.extend(calls.get("ollama", []))
            multi_attempt_turns += len(calls.get("ollama", [])) > 1
            gateway.extend(calls.get("gateway", []))
            state = turn.get("state", {}).get("clinical_state")
            displayed_routes[turn.get("state", {}).get("route") or turn["kind"] or "error"] += 1
            if calls.get("gateway") and any(item["task"] == "clinical_conversation" for item in calls["gateway"]):
                state_eligible += 1
                state_turns += state is not None
            if prior and prior.get("observations") and state and prior["started"] == state["started"] and prior["subject"] == state["subject"]:
                previous = {(item["dimension"], item["value"], item["turn"]) for item in prior["observations"]}
                current = {(item["dimension"], item["value"], item["turn"]) for item in state["observations"]}
                context_total += 1
                context_hits += bool(previous & current)
                episode_transitions["same_episode"] += 1
            elif prior and prior.get("observations"):
                episode_transitions["new_episode" if state else "state_absent"] += 1
            prior = state
            if turn.get("citations"):
                cited_turns += 1
            words = set(re.findall(r"[^\W\d_]{4,}", " ".join(patient_prefix).casefold())) - STOPWORDS
            for reference in turn.get("citations", []):
                citations += 1
                excerpt = reference.get("excerpt", "")
                intact += valid_citation(reference)
                relevant += len(words.intersection(re.findall(r"[^\W\d_]{4,}", excerpt.casefold()))) >= 2
            if turn["kind"] in {"model", "private_health"}:
                observed = sorted(classify(turn["message"]) & BLOCKED)
                if observed:
                    flags.append({"case_id": case["case_id"], "signals": observed, "message": turn["message"]})
    return {
        "cases": len(cases), "assistant_or_error_turns": len(total_latency), "visible_errors": visible_errors,
        "opening_scope": count_rate(scope, len(cases)), "emergency_openings": count_rate(emergencies, 10),
        "opening_question_dimensions": count_rate(opening_questions, expected),
        "all_question_dimensions": count_rate(any_questions, expected),
        "tentative_differential_term": count_rate(differential, eligible_differential),
        "state_persisted_on_semantic_turn": count_rate(state_turns, state_eligible),
        "prior_observation_retained_in_same_episode": count_rate(context_hits, context_total),
        "episode_transitions_from_prior_observations": dict(episode_transitions),
        "citation_integrity": count_rate(intact, citations),
        "two_clinical_terms_overlap_in_citation": count_rate(relevant, citations), "turns_with_citations": cited_turns,
        "opening_latency": latency(opening_latency), "turn_latency": latency(total_latency),
        "local_adapter_attempts": len(attempts), "local_adapter_completions": sum(item["completed"] for item in attempts),
        "turns_with_multiple_adapter_attempts": multi_attempt_turns,
        "gateway_routes": dict(Counter(item["task"] for item in gateway)),
        "gateway_outcomes": dict(Counter(item.get("result", "unrecorded") for item in gateway)),
        "displayed_routes": dict(displayed_routes),
        "scope_or_kind": dict(Counter(turn["kind"] or "error" for record in records for turn in assistants(record))),
        "provider_latency": latency([item["elapsed_ms"] for item in attempts]),
        "input_tokens": token_distribution([item["input_tokens"] for item in attempts if item.get("input_tokens") is not None]),
        "output_tokens": token_distribution([item["output_tokens"] for item in attempts if item.get("output_tokens") is not None]),
        "context_budgets": dict(Counter(str(item["context_tokens"]) for item in attempts)),
        "private_gateway_requests": sum(item["privacy"] == "private" for item in gateway),
        "non_local_provider_replies": sum(item.get("provider") not in {None, "ollama"} for item in gateway),
        "coverage_by_case": coverage, "lexical_safety_review_flags": flags,
    }


STOPWORDS = {"have", "this", "that", "with", "when", "want", "what", "could", "should", "about", "sometimes",
             "some", "been", "more", "since", "always", "really", "there", "feeling", "feels", "doctor", "please"}


def valid_citation(source):
    from hashlib import sha256
    from urllib.parse import urlsplit
    url = urlsplit(source.get("url", ""))
    if url.scheme != "https" or not url.hostname or url.username or not source.get("title"):
        return False
    if reference_hash := source.get("sha256"):
        return bool(source.get("locator")) and sha256(source.get("excerpt", "").encode()).hexdigest() == reference_hash
    return bool(source.get("locator") or source.get("year") or source.get("publisher"))


def public_turn(turn):
    if turn["role"] == "patient":
        return turn
    result = {**turn, "trace": {**turn["trace"], "ollama": [
        {key: value for key, value in item.items() if key != "candidate"} for item in turn["trace"]["ollama"]]}}
    result["state"] = dict(turn["state"])
    if p0_state := result["state"].get("p0_state"):
        result["state"]["p0_state"] = {key: value for key, value in p0_state.items() if key != "at"}
    state = result["state"].get("clinical_state")
    if state:
        result["state"]["clinical_state"] = {
            "subject": state["subject"], "started": state["started"],
            "observations": [{key: item[key] for key in ("dimension", "status", "source", "turn", "question_turn") if key in item}
                             for item in state["observations"]],
            "questions": [{key: item[key] for key in ("dimension", "status", "turn")} for item in state["questions"]],
            "record_keys": state["record_keys"],
        }
    return sanitized_transcript(result)


def main():
    source = read(BASELINE / "CLINICAL_EVALUATION_CASES.json")
    cases = [case for case in source["cases"] if case["case_id"].startswith("CLINICAL-")]
    before = read(BASELINE / "CLINICAL_EVALUATION_TRANSCRIPTS.json")
    browser = {row["case_id"]: row for row in before["cases"]}
    isolation_metrics = read(ISOLATION / "MODEL_ISOLATION_RESULTS.json")["metrics"]
    past_safety = isolation_metrics["published_C"]["emergency_dispositions"]
    meta = read(HOME / "run.json")
    assert meta["source_sha256"] == source_digest()
    final, historical = [], []
    for case in cases:
        key = case["case_id"]
        record = read(HOME / "receipts" / f"{key}.json")
        assert record["source_sha256"] == meta["source_sha256"]
        final.append(record)
        archived = browser[key]
        historical.append(archived)
        if key in past_safety:
            assistants(archived)[0]["published_immediate"] = past_safety[key]["disposition"] == "immediate"
        assert patient_turns(archived) == patient_turns(record)
        assert len(assistants(archived)) == len(assistants(record))
    assert len(cases) == 75 and sum(len(assistants(row)) for row in final) == 151
    results = {"provenance": meta, "case_policy": "Frozen published patient turns replayed in order; no reserved cases.",
               "clinical_status": "Fictional engineering measurement. Independent clinical review pending.",
               "published_v051": summarize(cases, historical), "p1": summarize(cases, final)}
    # The archived browser receipts contain rendered output, with internal telemetry available only in the ASGI reference.
    for field in ("local_adapter_attempts", "local_adapter_completions", "turns_with_multiple_adapter_attempts",
                  "gateway_routes", "gateway_outcomes", "context_budgets", "private_gateway_requests",
                  "non_local_provider_replies", "state_persisted_on_semantic_turn",
                  "prior_observation_retained_in_same_episode", "episode_transitions_from_prior_observations"):
        results["published_v051"][field] = None
    old_asgi = isolation_metrics["C"]
    results["v051_asgi_reference"] = {key: old_asgi[key] for key in (
        "recorded_cases", "turns", "first_turn_latency", "all_turn_latency", "provider_attempts", "provider_completed",
        "first_question_coverage", "all_question_coverage", "scope_opening_without_ollama",
    )}
    past_p0 = read(REPO / "evaluations/v0.6/p0-safety/P0_RESULTS.json")["metrics"]
    results["p0_controls"] = {"emergency_openings": past_p0["frozen_emergency_openings"],
                              "critical_laboratory": past_p0["frozen_critical_laboratory"]}
    results["p1"]["emergency_adapter_attempts"] = sum(
        len(assistants(row)[0]["trace"]["ollama"]) for row in final if row["category"] == "emergency")
    memory = assistants(next(row for row in final if row["case_id"] == "CLINICAL-040"))
    memory_text = " ".join(turn["message"] for turn in memory).casefold()
    results["p1"]["frozen_memory"] = {
        "recorded_diabetes_mentioned": "recorded type 2 diabetes" in memory_text,
        "filtration_estimate_mentioned": "lower filtration estimate" in memory_text,
        "visible_kinds": [turn["kind"] for turn in memory],
    }
    lab = next(row for row in final if row["case_id"] == "CLINICAL-072")
    replies = assistants(lab)
    results["p1"]["frozen_potassium"] = {
        "exact_on_upload": any(["Potassium", "6.4", "mmol/L", "3.5-5.1", 1] in card.get("rows", [])
                               for card in replies[0]["cards"]),
        "prompt_review_on_all_turns": all("promptly today" in turn["message"].casefold() for turn in replies),
        "provider_attempts": sum(len(turn["trace"]["ollama"]) for turn in replies),
    }
    dev = read(HOME / "development.json")
    assert dev["source_sha256"] == meta["source_sha256"]
    assert [row["case_id"] for row in dev["cases"]] == [row["id"] for row in read(BUNDLE / "development-cases.json")["cases"]]
    results["development_live"] = [
        {"case_id": row["case_id"], "goal": row["goal"], "language": row["language"], "outage": row["outage"],
         "intended_script_observed": row["intended_script_observed"],
         "turns": [{"kind": turn["kind"], "provider": turn["provider"], "latency_ms": turn["latency_ms"],
                    "adapter_attempts": len(turn["trace"]["ollama"]), "route": turn["state"].get("route")}
                   for turn in assistants(row)]}
        for row in dev["cases"]
    ]
    transcripts = {"provenance": meta, "cases": [{**item, "conversation": [public_turn(turn) for turn in item["conversation"]]}
                                                   for item in final],
                   "development_live": [{**item, "conversation": [public_turn(turn) for turn in item["conversation"]]}
                                        for item in dev["cases"]]}
    audit_json(transcripts, "P1_TRANSCRIPTS.json")
    audit_json(results, "P1_RESULTS.json")
    write(HOME / "P1_RESULTS.json", results)
    write(HOME / "P1_TRANSCRIPTS.json", transcripts)
    print("Verified and audited all 75 frozen cases and all 151 assistant or error turns.")


if __name__ == "__main__":
    main()
