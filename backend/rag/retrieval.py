import json
import os
import re
import sqlite3
import threading
from functools import lru_cache

from .. import config
from ..agents.safety import CONTROL, IDENTIFIERS
from ..services.discovery.contracts import public_url
from ..sources import digest, file_hash, readonly
from .ranking import fuse, rerank

ROOT = config.KNOWLEDGE / "data"
ARCHIVE = ("pretraining-education", "7ef19bbb7c515138427f21493d2b108b801debecb2502fddef47fd60ee7b5119")
BOOK = ("product-integration-001", "8c1be3dd1f0c6ee01543e2e1a0a8bd8f4337ee74e5cf0607dd48f0f757e85d1b")
MODELS = {
    "bge_small": ("5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", "3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad"),
    "minilm_reranker": ("233902d25c440f23af6f7d6e94d2946bac0bee0a", "821d1aa69520101d6e0737f78a042ae25b19e5cb9160701909d10434f4aeb0ae"),
}
STOP = frozenset(
    "about after and any are before between both but can clinical could current define definition does drug effects "
    "explain for from guidelines have how information interaction interactions is it latest may "
    "meaning medication medical medicine please possible recommendations safe should side signs symptoms take taking "
    "tell than the their there these this those together treatment use what when where which with would you".split()
)
LICENSES = {"cc_by_4_0": "https://creativecommons.org/licenses/by/4.0/",
            "cc0_1_0": "https://creativecommons.org/publicdomain/zero/1.0/"}
MODEL_LOCK = threading.Lock()
WINDOWS_LIBRARIES = {
    "msvcp140.dll": "6fdc2c6fc1362c317ed65ae331dda329d4d03826feb8d79d635eaf8ba49764bc",
    "msvcp140_1.dll": "6284349a2262b2329aa75aa8559980f9b2775dc5ec3a9e9ecdf55648ac7f625a",
    "vcruntime140.dll": "d5a99b38807c3df803876ce5f1e71dc43cd7ac2c882582387e550941bc99cd00",
    "vcruntime140_1.dll": "68f948ea61695f85ff24d249077e312abb23267b3adc43679d35d781e9aa0244",
}


@lru_cache(maxsize=1)
def runtime():
    if os.name == "nt":
        home = config.KNOWLEDGE / "local-data/b1-native-runtime"
        if home.is_dir() and all(file_hash(home / name) == pin for name, pin in WINDOWS_LIBRARIES.items()):
            # Keep the search directory open for Torch's lazy native dependencies.
            dll_directory = os.add_dll_directory(str(home))
            import torch

            return torch, dll_directory
    import torch

    return torch, None


@lru_cache(maxsize=8)
def verify_index(home, pin, book, pointer_text, receipt_text, modified):
    pointer = json.loads(pointer_text)
    result = json.loads(receipt_text)
    name = pointer["generation"]
    directory = home / "indexes" / name if book else home / name
    db = (directory / ("vectors.sqlite3" if book else "education.sqlite3")).resolve(strict=True)
    if not db.is_relative_to(home.resolve()) or db.stat().st_size > 256 * 1024**2:
        raise ValueError("Invalid activated index path.")
    if ((pointer["authorization"], result["authorization"], result["generation"]) != (pin, pin, name)
            or file_hash(db) != result["vector_index_sha256" if book else "sha256"]):
        raise ValueError("Activated index does not match its receipt.")
    return db, name


def active(spec, *, book=False):
    folder, pin = spec
    home = config.KNOWLEDGE / "local-data" / folder
    pointer_bytes = (home / ("active.json" if book else "reference-active.json")).read_bytes()
    name = json.loads(pointer_bytes)["generation"]
    if not re.fullmatch(r"[0-9a-f]{64}", name):
        raise ValueError("Invalid index generation.")
    directory = home / "indexes" / name if book else home / name
    name_db = "vectors.sqlite3" if book else "education.sqlite3"
    return verify_index(home, pin, book, pointer_bytes, (directory / "result.json").read_bytes(),
                        (directory / name_db).stat().st_mtime_ns)


def terms(text):
    return tuple(dict.fromkeys(
        word for word in re.findall(r"[a-z][a-z0-9-]{2,}", text.casefold()) if word not in STOP
    ))[:12]


def source_raw(relative, fingerprint, storage="core"):
    if storage == "core":
        root = ROOT
    elif storage == "simple":
        root = config.DATA / "knowledge/sources"
    else:
        raise ValueError("Unknown local source storage.")
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or path.stat().st_size > 2_000_000:
        raise ValueError("Normalized source is outside the approved path or size.")
    raw = path.read_bytes()
    if digest(raw) != fingerprint:
        raise ValueError("Normalized source fingerprint changed.")
    return json.loads(raw)


def validate_archive(item, generation):
    original = source_raw(item["path"], item["file_sha256"], item.get("source_storage", "core"))
    if original["document_id"] != item["document_id"] or item["license_id"] != original["license_id"]:
        return None
    if "locator" in item:
        section, index, layout = item["locator"]
        if not (type(section) is int and 0 <= section < len(original["sections"])
                and type(index) is int and 0 <= index < 9999):
            return None
        text = original["sections"][section]["text"]
        if layout == "jats-abstract-lines":
            paragraphs = text.split("\n")
        elif layout == "paragraphs":
            paragraphs = re.split(r"\n\s*\n", text)
        else:
            return None
        if index >= len(paragraphs):
            return None
        actual = " ".join(paragraphs[index].split())
    else:
        heading, _, index = item["section"].rpartition(" · passage ")
        if not index.isdecimal() or not 1 <= int(index) < 10000:
            return None
        actual = ""
        for section in original["sections"]:
            if section["heading"] == heading:
                paragraphs = re.split(r"\n\s*\n", section["text"])
                if len(paragraphs) >= int(index):
                    actual = " ".join(paragraphs[int(index)-1].split())
                    if actual == item["text"]:
                        break
    if actual != item["text"] or digest(actual.encode()) != item["span_sha256"]:
        return None
    return citation(title=item["title"], url=item["source_url"], locator=item["section"],
                    license_id=item["license_id"], license_url=item["license_url"],
                    document=item["document_id"], kind=item["publication_type"], publisher=item["publisher"],
                    version=item["version"], fingerprint=item["span_sha256"], text=actual,
                    attribution=item["attribution"], generation=generation,
                    published_on=item.get("published_on"), revised_on=item.get("revised_on"))


def validate_book(item, generation):
    if item["book_id"] != "bc-pharmacology-ca-2023" or "rag" not in item["operations"]:
        return None
    original = source_raw(item["record_path"], item["record_sha256"])
    section = original["sections"][item["section"] - 1]
    actual = section["text"][item["start"]:item["end"]]
    if digest(actual.encode()) != item["text_sha256"]:
        return None
    return citation(title=item["title"], url=item["url"], locator=f'Section {item["section"]}, '
                    f'characters {item["start"]}–{item["end"]}', license_id=item["license"],
                    license_url=item["license_url"], document=item["document_id"], kind="textbook",
                    publisher=item["publisher"], version=item["version"], fingerprint=item["text_sha256"],
                    text=actual, attribution=item["attribution"], generation=generation)


def citation(*, title, url, locator, license_id, license_url, document, kind, publisher,
             version, fingerprint, text, attribution, generation, published_on=None, revised_on=None):
    if (LICENSES.get(license_id) != license_url or not url.startswith("https://")
            or not public_url(url) or not 30 <= len(text) <= 2200 or CONTROL.search(text)
            or IDENTIFIERS.search(text) or re.search(r"\b(?:patient presented|was admitted|case report)\b", text, re.I)):
        return None
    return dict(title=title, url=url, locator=locator, license=license_id, license_url=license_url,
                document=document, kind=kind, publisher=publisher, version=version, generation=generation,
                sha256=fingerprint, excerpt=text, attribution=attribution,
                published_on=published_on, revised_on=revised_on)


@lru_cache(maxsize=2)
def model(name):
    torch, _ = runtime()
    from transformers import AutoModel, AutoModelForSequenceClassification, AutoTokenizer

    revision, expected = MODELS[name]
    home = ROOT / "models/embeddings" / name / revision
    if expected and file_hash(home / "model.safetensors") != expected:
        raise ValueError("Encoder weights failed fingerprint verification.")
    torch.set_num_threads(4)
    family = AutoModel if name == "bge_small" else AutoModelForSequenceClassification
    options = {"local_files_only": True, "trust_remote_code": False}
    return AutoTokenizer.from_pretrained(home, **options), family.from_pretrained(home, **options).eval()


def embed(query, *, passage=False):
    torch, _ = runtime()

    tokenizer, encoder = model("bge_small")
    prefix = "" if passage else "Represent this sentence for searching relevant passages: "
    batch = tokenizer(prefix + query, return_tensors="pt", truncation=True, max_length=384)
    with torch.inference_mode():
        hidden = encoder(**batch).last_hidden_state[:, 0]
        return torch.nn.functional.normalize(hidden, p=2, dim=1)[0].numpy()


def cross_score(question, bodies, seconds):
    torch, _ = runtime()

    tokenizer, encoder = model("minilm_reranker")
    encoded = tokenizer([question] * len(bodies), list(bodies), padding=True,
                        truncation=True, max_length=384, return_tensors="pt")
    with torch.inference_mode():
        return encoder(**encoded).logits.flatten().tolist()


def education(query, *, purpose="education"):
    import numpy as np

    tokens = terms(query)
    if not tokens:
        return [], "no_evidence"
    lexical, vectors, items = [], [], {}
    opened = False
    expression = " OR ".join(f'"{token}"' for token in tokens)
    local_index = config.DATA / "knowledge/approved-local.sqlite3"
    for spec, book in ((ARCHIVE, False), (BOOK, True), (None, False)):
        if book and purpose == "guideline":
            continue
        try:
            path, generation = active(spec, book=book) if spec else (local_index, "simple-reviewed-local")
            with readonly(path, immutable=spec is not None) as db:
                opened = True
                if book:
                    rows = [
                        (key, packet, vector, 0.0) for key, packet, vector in db.execute(
                            "SELECT id,packet,vector FROM vectors ORDER BY id LIMIT 4000"
                        ) if set(tokens).intersection(terms(json.loads(packet)["title"]))
                    ][:48]
                else:
                    rows = db.execute(
                        "SELECT p.id,p.record,p.vector,bm25(fts,0,3,1) FROM fts JOIN passages p "
                        "ON p.id=fts.id WHERE fts MATCH ? ORDER BY 4,p.id LIMIT 48", (expression,)
                    ).fetchall()
        except (OSError, KeyError, ValueError, sqlite3.Error):
            continue
        for key, raw, vector, score in rows:
            try:
                item = json.loads(raw)
                source = validate_book(item, generation) if book else validate_archive(item, generation)
            except (OSError, KeyError, TypeError, ValueError, IndexError):
                continue
            if not source:
                continue
            body = source["excerpt"]
            title_matches = set(tokens).intersection(terms(source["title"]))
            combined = set(terms(source["title"]) + tuple(re.findall(r"[a-z][a-z0-9-]{2,}", body.casefold())))
            overlap = len(set(tokens) & combined)
            if purpose == "guideline" and "guideline" not in source["kind"].casefold():
                continue
            if purpose == "interaction":
                # Both drug names must be represented and the actual source must discuss an interaction.
                if len(tokens) < 2 or overlap != len(tokens) or not re.search(r"\binteract\w*\b", body, re.I):
                    continue
            elif not title_matches and overlap < min(2, len(tokens)):
                continue
            elif overlap < min(2, len(tokens)) and len(tokens) > 2:
                continue
            key = f"{generation}:{key}"
            lexical.append(dict(id=key, body=body, score=len(title_matches)*3 + overlap - score))
            vectors.append(vector)
            items[key] = source
    if not lexical:
        return [], "no_evidence" if opened else "index_unavailable"
    vector_rows = []
    mode = "lexical"
    if MODEL_LOCK.acquire(timeout=0.25):
        try:
            matrix = np.frombuffer(b"".join(vectors), dtype="<f4").reshape((-1, 384))
            scores = matrix @ embed(query)
            vector_rows = [
                dict(id=lexical[i]["id"], body=lexical[i]["body"], score=float(scores[i]))
                for i in np.argsort(-scores, kind="stable")[:20]
            ]
            mode = "hybrid"
            order = fuse({"lexical": sorted(lexical, key=lambda row: -row["score"]), "dense": vector_rows})
            order = rerank(order, query, cross_score, min(6, len(order)), 8)
            mode = "hybrid_reranked"
        except (OSError, ImportError, RuntimeError, ValueError, AttributeError):
            order = fuse({"lexical": sorted(lexical, key=lambda row: -row["score"]), "dense": vector_rows})
        finally:
            MODEL_LOCK.release()
    else:
        order = fuse({"lexical": sorted(lexical, key=lambda row: -row["score"])})
    results = {}
    for row in order:
        item = items[row.id]
        results.setdefault(item["document"], item)
        if len(results) == 3:
            break
    return list(results.values()), mode
