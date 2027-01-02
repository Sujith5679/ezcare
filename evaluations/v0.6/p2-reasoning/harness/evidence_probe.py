"""Audit approved local evidence receipts and check independent search queries."""

import asyncio
from collections import Counter
import os
import sys
from time import perf_counter

from replay_frozen import BUNDLE, HOME, REPO, replay

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
sys.path.insert(0, str(REPO))
from backend.agents.clinical_conversation import supported_features
from backend.rag import retrieval
from backend.sources import file_hash


def assets():
    reports = []
    for spec, book in ((retrieval.ARCHIVE, False), (retrieval.BOOK, True)):
        try:
            path, generation = retrieval.active(spec, book=book)
            proof = retrieval.proof_path()
            rows, _ = retrieval.catalog(path, path.stat().st_mtime_ns, proof, proof.stat().st_mtime_ns, generation, book)
            reports.append({"collection": spec[0], "generation": generation, "index_sha256": file_hash(path),
                            "proof_sha256": file_hash(proof), "usages": "authorized local retrieval",
                            "passages": len(rows), "documents": len({row["document"] for _, row in rows}),
                            "licences": dict(Counter(row["license"] for _, row in rows)),
                            "types": dict(Counter(row["kind"] for _, row in rows))})
        except (OSError, ValueError, KeyError) as error:
            reports.append({"collection": spec[0], "unavailable": type(error).__name__})
    return reports


async def search(queries):
    results = []
    for query in queries:
        topic, observations = query["topic"], query["observations"]
        features = [retrieval.clinical_terms(span) for span in observations.split(" and ")]
        start = perf_counter()
        plain, plain_mode = await retrieval.aeducation(topic + " " + observations, patient_facing=True, seconds=3)
        plain_ms = round(1000 * (perf_counter() - start))
        start = perf_counter()
        normalized = " ".join(sorted(set().union(*features)))
        clinical, clinical_mode = await retrieval.aeducation(topic + " " + normalized, patient_facing=True,
                                                              claim_topic=topic, population=query["population"], seconds=3)
        clinical_ms = round(1000 * (perf_counter() - start))
        outcomes = []
        for items in (plain, clinical):
            scored = [supported_features(topic, item, features) for item in items]
            outcomes.append({"sources": [item["title"] for item in items],
                             "matched_title_at_3": query.get("title") in {item["title"] for item in items},
                             "excluded_title_retrieved": query.get("exclude") in {item["title"] for item in items},
                             "eligible_support_pair": any(len(support) >= 2 and not conflict for support, conflict in scored)})
        results.append({"id": query["id"], "ordinary": {**outcomes[0], "mode": plain_mode, "milliseconds": plain_ms},
                        "clinical": {**outcomes[1], "mode": clinical_mode, "milliseconds": clinical_ms}})
    return results


if __name__ == "__main__":
    fixtures = replay.read(BUNDLE / "evidence-queries.json")
    replay.write(HOME / "evidence.json", {"source_sha256": replay.source_digest(), "collections": assets(),
                                         "queries": asyncio.run(search(fixtures["queries"]))})
    print(f"Audited the local corpus and ran {len(fixtures['queries'])} evidence queries.")
