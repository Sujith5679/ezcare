import asyncio
import json
import os
import re
import sqlite3
import threading
import time
from functools import lru_cache

from .. import config
from ..agents.safety import CONTROL, IDENTIFIERS, PERSONAL
from ..services.discovery.contracts import public_url
from ..sources import digest, file_hash, readonly
from .ranking import fuse, rerank
from .reference_cards import clinical_references, references

ROOT = config.KNOWLEDGE / "data"
ARCHIVE = ("pretraining-education", "7ef19bbb7c515138427f21493d2b108b801debecb2502fddef47fd60ee7b5119")
BOOK = ("product-integration-001", "8c1be3dd1f0c6ee01543e2e1a0a8bd8f4337ee74e5cf0607dd48f0f757e85d1b")
MODELS = {
    "bge_small": ("5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", "3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad"),
    "minilm_reranker": ("233902d25c440f23af6f7d6e94d2946bac0bee0a", "821d1aa69520101d6e0737f78a042ae25b19e5cb9160701909d10434f4aeb0ae"),
}
STOP = frozenset(
    "about after and any are before between both but can clinical could current define definition does drug effects "
    "explain for from guideline guidelines guidance protocol have how information interaction interactions is it its latest may "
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


@lru_cache(maxsize=4)
def _proof_path(path, modified, receipt):
    expected = json.loads(receipt)["files"]["proofs.sqlite3"]["sha256"]
    if file_hash(path) != expected:
        raise ValueError("Portable evidence proof checksum changed.")
    return path


def proof_path():
    path = config.KNOWLEDGE / "proofs.sqlite3"
    return _proof_path(path, path.stat().st_mtime_ns, (config.KNOWLEDGE / "bundle.json").read_bytes())


def projected(proof, generation, key, raw):
    record = proof.execute(
        "SELECT evidence FROM proof WHERE generation=? AND id=? AND packet_sha=?",
        (generation, key, digest(raw.encode())),
    ).fetchone()
    if record is None:
        return None
    result = json.loads(record[0])
    if result["generation"] != generation or digest(result["excerpt"].encode()) != result["sha256"]:
        return None
    return result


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
    receipt = json.loads((config.KNOWLEDGE / config.ASSET_MANIFEST).read_bytes())["files"]
    for filename in ("config.json", "tokenizer_config.json", "tokenizer.json", "special_tokens_map.json", "vocab.txt"):
        path = home / filename
        row = receipt.get(path.relative_to(config.KNOWLEDGE).as_posix(), {})
        if not path.is_file() or path.stat().st_size != row.get("bytes") or file_hash(path) != row.get("sha256"):
            raise ValueError("Local encoder configuration failed bundle verification.")
    if (home / "chat_template.jinja").exists() or (home / "chat_templates").exists():
        raise ValueError("Embedding models do not use chat templates.")
    if json.loads((home / "config.json").read_bytes()).get("model_type") != "bert":
        raise ValueError("Unsupported local encoder architecture.")
    torch.set_num_threads(2)
    family = AutoModel if name == "bge_small" else AutoModelForSequenceClassification
    options = {"local_files_only": True, "trust_remote_code": False}
    tokenizer = AutoTokenizer.from_pretrained(home, **options)
    encoder = family.from_pretrained(home, use_safetensors=True, attn_implementation="eager", **options)
    return tokenizer, encoder.eval()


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


ALIASES = {
    "high blood pressure": "hypertension", "sugar diabetes": "diabetes",
    "anaemia": "anemia", "paracetamol": "acetaminophen", "tuberculosis": "tuberculosis tb",
    "நீரிழிவு": "diabetes", "உயர் இரத்த அழுத்தம்": "hypertension", "மதுமேகம்": "diabetes",
    "रक्तचाप": "blood pressure", "मधुमेह": "diabetes", "रक्त शर्करा": "glucose blood sugar",
    "अस्थमा": "asthma", "ஆஸ்துமா": "asthma", "रक्ताल्पता": "anemia", "இரத்த சோகை": "anemia",
}


PUBLIC_TOPICS = frozenset((*ALIASES, *ALIASES.values(), "asthma", "hypertension", "diabetes", "migraine", "anemia"))

CLINICAL_ALIASES = {
    r"\b(?:pain or )?(?:stings?|stinging|burn(?:s|ing)?|pain(?:ful)?) (?:when|while) (?:i |you |they )?"
    r"(?:pee(?:ing)?|urinate|urinat(?:ing|ion)|pass(?:ing)? urine)\b": "dysuria",
    r"\b(?:burning with urination|painful urination|burning urination)\b": "dysuria",
    r"\b(?:frequent(?:ly)? (?:urge to urinate|urination|peeing)|(?:increased )?urinary frequency|"
    r"peeing (?:a lot|often)|need(?:ing)? to pee (?:a lot|often)|"
    r"(?:pee|urinate|go) (?:much |a lot )?more often)\b": "frequency",
    r"\b(?:blocked (?:up )?nose|nose (?:(?:is|feels) )?blocked|stuffy nose|nose (?:is|feels) stuffy|nasal congestion)\b": "congestion",
    r"\b(?:cheek pressure|pressure (?:in|around|across|behind) (?:(?:my|the) )?(?:cheeks|face)|facial pressure)\b": "facepressure",
    r"\b(?:regurgitat(?:ion|e|ed|ing)|(?:sour|acidic|bitter) (?:liquid|fluid) (?:comes? |came )?(?:back|up|returns?)"
    r" (?:in|into|to) (?:(?:my|the|your) )?(?:mouth|throat)|return of stomach contents (?:in|into|to)"
    r" (?:(?:my|the|your) )?(?:mouth|throat))\b": "regurgitation",
    r"\b(?:short of breath|breathlessness|shortness of breath|winded)\b": "dyspnea",
    r"\b(?:tiredness|tired|fatigue|wiped out)\b": "fatigue",
    r"\b(?:dizzy|dizziness|lightheadedness|lightheaded)\b": "dizziness",
    r"\b(?:heavy (?:menstrual )?(?:periods|bleeding|menses)|periods? (?:has|have) been (?:very )?heavy)\b": "heavymenses",
    r"\b(?:urinary tract infection|uti)\b": "urinaryinfection",
    r"\b(?:bladder infection|cystitis)\b": "bladderinfection",
    r"\b(?:gastroesophageal reflux disease|gastroesophageal reflux|acid reflux|gerd)\b": "reflux",
    r"\b(?:sinus infection|sinusitis)\b": "sinusitis",
}


def clinical_terms(text):
    normal = rewrite(text).casefold()
    for pattern, replacement in CLINICAL_ALIASES.items():
        normal = re.sub(pattern, replacement, normal)
    return set(terms(normal)) - {"patient", "pain", "hurt", "feel", "feels", "feeling", "reported", "symptom",
                                 "really", "could", "some", "also", "since", "often", "now", "only", "has", "our"}


def compound_parts(text):
    parts = [part.strip(" ?.!,") for part in re.split(r"\band\b|\s+(?:மற்றும்|और)\s+|;", text, maxsplit=1, flags=re.I)]
    return parts if len(parts) == 2 and all(terms(rewrite(part)) for part in parts) else []


def rewrite(text):
    for phrase, term in ALIASES.items():
        text = re.sub(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", term, text, flags=re.I)
    return text


def query_paths(text, purpose):
    expanded = rewrite(text)
    parts = compound_parts(expanded) if purpose == "education" else []
    alternatives = [expanded, *parts] if purpose != "interaction" else []
    return list(dict.fromkeys([text, *alternatives]))


@lru_cache(maxsize=8)
def catalog(path, modified, proof, proof_modified, generation, book):
    import numpy as np

    rows = []
    with readonly(path) as db, readonly(proof) as evidence_db:
        sql = "SELECT id,packet,vector FROM vectors" if book else "SELECT id,record,vector FROM passages"
        for key, raw, vector in db.execute(sql + " ORDER BY id LIMIT 12000"):
            source = projected(evidence_db, generation, key, raw)
            if source:
                rows.append((key, source, vector))
    matrix = np.frombuffer(b"".join(row[2] for row in rows), dtype="<f4").reshape((-1, 384))
    return tuple((key, record) for key, record, _ in rows), matrix


def acceptable(source, wanted, purpose, published_after, semantic=None):
    if not wanted or (published_after and (source.get("published_on") or "") < published_after):
        return False
    body = source["excerpt"]
    title = set(terms(source["title"]))
    if purpose == "guideline":
        return "guideline" in source["kind"].casefold() and bool(wanted & title)
    combined = set(re.findall(r"[a-z][a-z0-9-]{2,}", body.casefold())) | title
    overlap = len(wanted & combined)
    if purpose == "interaction":
        return len(wanted) >= 2 and overlap == len(wanted) and bool(re.search(r"\binteract\w*\b", body, re.I))
    return overlap >= min(2, len(wanted)) or (
        purpose == "education" and overlap > 0 and semantic is not None and semantic >= .69
    )


def opposing_pair(sources, wanted):
    """Flag literal opposite wording across documents. Leave interpretation to the reader."""
    claims = {}
    for source in sources:
        for raw in re.split(r"(?<=[.!?])\s+|\n+", source["excerpt"]):
            statement = " ".join(raw.casefold().split()).strip(" ,:")
            if re.search(r"\b(?:not only|not necessarily|unless|may|might)\b", statement):
                continue
            statement = re.sub(r"\b(does|do|did|is|are|was|were|has|have|can|could|should)n['’]t\b",
                               r"\1 not",statement)
            statement = re.sub(r"\bcannot\b","can not",statement)
            negatives = re.findall(r"\b(?:not|never)\b", statement)
            key = re.sub(r"\bdoes not ([a-z]+)\b", lambda match: match[1] + "s", statement)
            key = re.sub(r"\b(?:do not|not|never)\s+", "", key).rstrip(".!?")
            if len(negatives) > 1 or len(key.split()) < 5 or not wanted.intersection(terms(key)):
                continue
            direction = bool(negatives)
            opposing = claims.get((key, not direction))
            if opposing and opposing["document"] != source["document"]:
                return [opposing, source]
            claims[(key, direction)] = source
    return []


SPECIAL_POPULATION = re.compile(
    r"\b(?:neonat\w*|newborn\w*|infan\w*|p(?:ae|e)diatr\w*|children|adolescent\w*|"
    r"pregnan\w*|postpartum|rodent\w*|mice|murine|rat model\w*|animal model\w*|dent\w*|in vitro)\b", re.I,
)


def patient_relevance(source, query, wanted):
    title = source["title"]
    source_population = {word.casefold()[:5] for word in SPECIAL_POPULATION.findall(title)}
    query_population = {word.casefold()[:5] for word in SPECIAL_POPULATION.findall(query)}
    if source_population - query_population:
        return False
    topic = set(terms(title))
    if not wanted & topic:
        return False
    excerpt = set(terms(source["excerpt"]))
    return bool(wanted & excerpt)


def education(query, *, purpose="education", published_after=None, cancelled=lambda: False, seconds=20,
              allow_models=True, patient_facing=False, claim_topic=None, population=()):
    import numpy as np

    if CONTROL.search(query) or IDENTIFIERS.search(query) or PERSONAL.search(query):
        return [], "scope_restricted"
    cards = (clinical_references(claim_topic) if claim_topic else references(query)) if purpose == "education" and not published_after else []
    if patient_facing and purpose == "education":
        public_topics = re.findall(
            r"\b(?:high blood pressure|blood pressure|diabetes|dengue|asthma|an[ae]mia|"
            r"hypertension|influenza|migraine|cholesterol|tuberculosis|kidney disease|vitamin d|fever)\b",
            query, re.I,
        )
        anchors = {term for topic in public_topics for term in terms(rewrite(topic))}
    else:
        anchors = set()
    if cards and re.fullmatch(r"(?:what (?:is|are|does)|define|meaning of|explain)?\s*(?:a1c|hba1c|egfr|uacr|hemoglobin a1c|glomerular filtration rate|urine albumin)(?:\s+(?:test|mean|definition))*[?.!]*", query.strip(), re.I):
        return cards, "reviewed_reference"
    # Claim retrieval uses a focused topic path and a joined topic/observation path.
    paths = list(dict.fromkeys([rewrite(claim_topic), rewrite(query)])) if claim_topic else query_paths(query, purpose)
    token_set = set(terms(query))
    wanted = set(term for variant in paths for term in terms(variant))
    if not wanted:
        return [], "no_evidence"
    timeout = time.monotonic() + seconds
    rankings, bank = {}, {}
    index_opened = False
    snapshots = []
    for spec, book in ((ARCHIVE, False), (BOOK, True)):
        if purpose == "guideline" and book:
            continue
        try:
            path, generation = active(spec, book=book)
            proof = proof_path()
            rows, matrix = catalog(path, path.stat().st_mtime_ns, proof, proof.stat().st_mtime_ns, generation, book)
            index_opened = True
            snapshots.append((generation, rows, matrix))
            by_key = dict(rows)
            with readonly(path) as db:
                for i, variant in enumerate(paths):
                    tokens = terms(variant)
                    if not tokens:
                        continue
                    path_wanted = token_set if purpose == "interaction" else set(tokens)
                    if book:
                        hits = sorted(
                            ((key, len(set(tokens) & set(terms(source["title"])))) for key, source in rows),
                            key=lambda hit: -hit[1],
                        )[:36]
                        hits = [(key, score) for key, score in hits if score]
                    else:
                        expression = " OR ".join(f'"{token}"' for token in tokens)
                        hits = db.execute("SELECT id,-bm25(fts,0,3,1) FROM fts WHERE fts MATCH ? ORDER BY 2 DESC,id LIMIT 48",
                                          (expression,)).fetchall()
                    ranked = []
                    for key, score in hits:
                        source = by_key.get(key)
                        if source and acceptable(source, path_wanted, purpose, published_after):
                            name = f"{generation}:{key}"
                            bank[name] = source
                            title_hits = len(path_wanted & set(terms(source["title"])))
                            ranked.append(dict(id=name, body=f"{source['title']}\n{source['excerpt']}",
                                               score=score + title_hits * 3))
                    rankings[f"{generation}:bm25:{i}"] = sorted(ranked, key=lambda row: -row["score"])
        except (OSError, KeyError, ValueError, sqlite3.Error):
            continue
    local_index = config.DATA / "knowledge/approved-local.sqlite3"
    try:
        with readonly(local_index, immutable=False) as db:
            index_opened = True
            expression = " OR ".join(f'"{token}"' for token in sorted(wanted))
            hits = db.execute("""SELECT p.id,p.record,p.vector,-bm25(fts,0,3,1) FROM fts JOIN passages p
                                  ON p.id=fts.id WHERE fts MATCH ? ORDER BY 4 DESC,p.id LIMIT 48""", (expression,)).fetchall()
        local, vectors = [], []
        for key, raw, vector, score in hits:
            try:
                source = validate_archive(json.loads(raw), "simple-reviewed-local")
            except (OSError, KeyError, TypeError, ValueError):
                continue
            if source and acceptable(source, token_set if purpose == "interaction" else wanted, purpose, published_after):
                name = f"local:{key}"
                bank[name] = source
                local.append(dict(id=name, score=score, body=f"{source['title']}\n{source['excerpt']}"))
                vectors.append(vector)
        rankings["local:bm25"] = local
        if local:
            snapshots.append(("local", tuple((row["id"].removeprefix("local:"), bank[row["id"]]) for row in local),
                              np.frombuffer(b"".join(vectors), dtype="<f4").reshape((-1, 384))))
    except (OSError, ValueError, sqlite3.Error):
        pass
    order = fuse(rankings)
    mode = "lexical"
    if cancelled():
        return [], "cancelled"
    if allow_models and snapshots and not (claim_topic and cards) and MODEL_LOCK.acquire(timeout=.25):
        try:
            for i, variant in enumerate(paths[:3]):
                if cancelled() or time.monotonic() >= timeout:
                    break
                name = variant.strip().casefold()
                vector = embed(name if name in PUBLIC_TOPICS else variant)
                path_wanted = token_set if purpose == "interaction" else set(terms(variant))
                ranked = []
                for generation, rows, matrix in snapshots:
                    scores = matrix @ vector
                    for k in np.argsort(-scores, kind="stable")[:24]:
                        key, source = rows[k]
                        score = float(scores[k])
                        if not acceptable(source, path_wanted,
                                          purpose, published_after, score):
                            continue
                        name = f"{generation}:{key}"
                        bank[name] = source
                        ranked.append(dict(id=name, body=f"{source['title']}\n{source['excerpt']}", score=score))
                rankings[f"dense:{i}"] = sorted(ranked, key=lambda row: -row["score"])[:30]
            order = fuse(rankings)
            if any(name.startswith("dense:") for name in rankings):
                mode = "hybrid"
            if order and not cancelled() and time.monotonic() < timeout:
                order = rerank(order, rewrite(query), cross_score, min(10, len(order)),
                               min(8, timeout - time.monotonic()))
                mode = "hybrid_reranked"
        except (OSError, ImportError, RuntimeError, ValueError, AttributeError):
            pass
        finally:
            MODEL_LOCK.release()
    if cancelled():
        return [], "cancelled"
    ranked = [bank[row.id] for row in order]
    if patient_facing and purpose == "education":
        ranked = [item for item in ranked if patient_relevance(item, query, anchors or wanted)]
        ranked.sort(key=lambda item: 0 if re.search(r"guideline|health education|patient information", item["kind"], re.I) else 1)
    if claim_topic:
        anchor = clinical_terms(claim_topic)
        ranked = [item for item in [*cards, *ranked] if claim_applicable(item, anchor, population)]
        cards = []
        ranked.sort(key=lambda item: evidence_priority(item))
    conflict = opposing_pair(ranked[:10], wanted)
    if conflict:
        return conflict, f"{mode}_conflict"
    priority = []
    if purpose == "education" and not claim_topic:
        for part in compound_parts(rewrite(query)):
            wanted_part = set(terms(part))
            match = next((item for item in ranked if wanted_part.intersection(terms(item["title"]))), None)
            if match:
                priority.append(match)
    results, spans, context_chars = {}, set(), 0
    source_sections = set()
    fingerprints = []
    for item in [*cards, *priority, *ranked]:
        if item["document"] in results or item["sha256"] in spans or context_chars + len(item["excerpt"]) > 4100:
            continue
        section = (item["url"].split("#", 1)[0], " ".join(item["title"].casefold().split()))
        if section in source_sections:
            continue
        words = re.findall(r"\w+",item["excerpt"].casefold())
        blocks = set(zip(words,words[1:],words[2:],words[3:]))
        if len(blocks) >= 12 and any(10*len(blocks & prior) >= 9*len(blocks | prior) for prior in fingerprints):
            continue
        results[item["document"]] = item
        fingerprints.append(blocks)
        spans.add(item["sha256"])
        source_sections.add(section)
        context_chars += len(item["excerpt"])
        if len(results) == 3:
            break
    if results:
        return list(results.values()), mode if ranked else "reviewed_reference"
    return [], "no_evidence" if index_opened else "index_unavailable"


def evidence_priority(source):
    kind = source["kind"].casefold()
    return 0 if re.search(r"guideline|government health education", kind) else (
        1 if "systematic" in kind or "meta_anal" in kind else 2)


POPULATIONS = {
    "child": r"\b(?:neonat\w*|infan\w*|p(?:ae|e)diatr\w*|child\w*|adolescent\w*|teen\w*)\b",
    "pregnancy": r"\b(?:pregnan\w*|postpartum|antenatal|maternal)\b",
    "older": r"\b(?:older adults?|elderly|geriatr\w*)\b",
    "adult": r"\badults?\b",
}


def claim_applicable(source, anchor, population):
    title = source["title"]
    populations = {name for name, pattern in POPULATIONS.items() if re.search(pattern, title, re.I)}
    if source.get("population") == "adult":
        populations.add("adult")
    if {"child", "pregnancy", "older"} & (populations - set(population)):
        return False
    if populations == {"adult"} and set(population) & {"child", "pregnancy"}:
        return False
    return (evidence_priority(source) < 2 and bool(anchor) and anchor <= clinical_terms(title)
            and not re.search(r"\b(?:mice|murine|rats?|animal|in vitro|dental|protocol|case report)\b", title, re.I))


async def aeducation(query, **options):
    from ..services.chat_progress import activity

    activity("references")
    flag = threading.Event()
    try:
        async with asyncio.timeout(options.get("seconds", 22) if options.get("claim_topic") else 22):
            return await asyncio.to_thread(education, query, cancelled=flag.is_set, **options)
    except TimeoutError:
        flag.set()
        if options.get("claim_topic"):
            return [], "timeout"
        fallback = threading.Event()
        try:
            async with asyncio.timeout(3):
                rows, mode = await asyncio.to_thread(education,query,allow_models=False,cancelled=fallback.is_set,**options)
                return rows, ("lexical_fallback" if mode=="lexical" else mode)
        except TimeoutError:
            return [], "timeout"
        finally:
            fallback.set()
    finally:
        flag.set()
