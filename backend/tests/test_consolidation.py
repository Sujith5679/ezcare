import asyncio
import json
import zipfile

import httpx
import pytest

from backend import config
from backend.providers import chat
from backend.sources import digest
from scripts import prepare_datasets, setup_assets


def test_legacy_bundle_import_only_extracts_application_assets(tmp_path):
    archive, target = tmp_path / "legacy.zip", tmp_path / "assets"
    target.mkdir()
    files = {"provenance/test.txt": b"retained rights metadata",
             setup_assets.LEGACY_INFERENCE + "models/fixture": b"omit old inference"}
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(setup_assets.MANIFEST, json.dumps({
            "schema": 1, "with_medgemma2": True,
            "files": {name: {"bytes": len(value), "sha256": digest(value)} for name, value in files.items()},
        }))
        for name, value in files.items():
            bundle.writestr(name, value)
    setup_assets.unpack(archive, target)
    assert setup_assets.verify(target) == 1
    assert not (target / setup_assets.LEGACY_INFERENCE).exists()


@pytest.mark.parametrize("missing_server", [False, True])
def test_optional_provider_has_actionable_errors(monkeypatch, missing_server):
    monkeypatch.setattr(config, "PROVIDER", "ollama")
    monkeypatch.setattr(config, "MODEL", "medgemma2:e4b")
    monkeypatch.setattr(config, "OLLAMA", "http://127.0.0.1:11485")
    original = chat.OllamaProvider

    def handle(request):
        assert str(request.url) == "http://127.0.0.1:11485/api/chat"
        assert not request.headers.get("Authorization")
        assert json.loads(request.content)["options"]["num_gpu"] == 0
        if missing_server:
            raise httpx.ConnectError("Unavailable", request=request)
        return httpx.Response(404, json={"error": "model not found"})

    monkeypatch.setattr(chat, "OllamaProvider",
                        lambda *args, **kwargs: original(*args, transport=httpx.MockTransport(handle), **kwargs))
    with pytest.raises(chat.ProviderError, match="OLLAMA_BASE_URL" if missing_server else "ollama list"):
        asyncio.run(chat.generate([{"role": "user", "content": "Fictional greeting"}], []))


def test_preparation_blocks_held_near_duplicate_hash_mismatch_and_privacy(tmp_path):
    def source(key, rows, operation="training", family=None, allowed=True, task="instruction_following"):
        body = "".join(json.dumps(row) + "\n" for row in rows).encode()
        path = tmp_path / (key + ".jsonl")
        path.write_bytes(body)
        return {"id": key, "family": family or key, "path": path.name, "sha256": digest(body),
                "license": "fixture-local", "license_url": "https://example.test/rights", "review_ref": "synthetic-check",
                "privacy": "reviewed_clear", "quality": "reviewed", "clinical_review": "synthetic_nonclinical",
                "task": task, "operation": operation,
                "permissions": {operation: "approved" if allowed else "held"}}

    prompt = "Summarize the fictional report using only the exact units and values in the supplied public fixture"
    changed = prompt + " today"
    sample = {"prompt": "Explain HbA1c in this fictional terminology exercise", "response": "Use the provided test label only."}
    data = {"version": 1, "sources": [
        source("evaluation", [{"prompt": prompt, "answer": "Use the literal document."}], "evaluation"),
        source("near", [{"question": changed, "answer": "Different fictional response."}]),
        source("legitimate", [sample, sample]),
        source("private", [{"prompt": "Print patient id: NOTREAL", "response": "Unreviewed fictional example"}]),
        source("held", [sample], allowed=False),
        source("body", [{"text": "Arbitrary reference prose does not supply an instruction answer pair."}]),
        source("frozen", [sample], family="existing-evaluation"),
    ]}
    report, sets = prepare_datasets.prepare(data, tmp_path, {"existing-evaluation"})
    assert len(sets["held_out"]) == 1
    kept = sets["train"] + sets["validation"]
    # The frozen row duplicates the legitimate prompt and holds that whole component out.
    assert kept == []
    assert report["exclusions"]["excluded_near_or_held_out"] == 4
    assert report["quarantine_reasons"] == {"privacy_signal": 1, "rights_or_review_hold": 1, "shape_or_quality": 1}
    report, sets = prepare_datasets.prepare({"version": 1, "sources": [data["sources"][2]]}, tmp_path, set())
    kept = sets["train"] + sets["validation"]
    assert len(kept) == 1 and kept[0]["terms"] == ["hemoglobin A1C"]
    assert report["exclusions"]["exact_duplicates"] == 1
    data["sources"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="hash mismatch"):
        prepare_datasets.prepare(data, tmp_path, set())

    def referenced(key, role, words, url):
        packet = source(key, [{"prompt": words, "response": "Original fictional response."}], role)
        return {**packet, "source_url": url}

    reference = {"version": 1, "sources": [
        referenced("reference-eval", "evaluation", "Which label was attached to the package?",
                   "https://example.test/archive/item/?id=12&utm_source=fixture#page"),
        referenced("reference-train", "training", "Identify the date from this mock register.",
                   "https://example.test/archive/item?id=12"),
    ]}
    report, sets = prepare_datasets.prepare(reference, tmp_path, set())
    assert len(sets["held_out"]) == 1
    assert report["exclusions"]["excluded_near_or_held_out"] == 1
