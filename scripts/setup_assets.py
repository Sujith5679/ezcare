"""Prepare or import a private, fingerprinted EzCare Simple asset bundle."""

import argparse
import json
import re
import shutil
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath
from uuid import uuid4

from backend import config
from backend.rag import retrieval
from backend.sources import digest, file_hash, readonly

DESTINATION = config.ROOT / "data/assets"
MANIFEST = config.ASSET_MANIFEST
SCHEMA = 1
MAX_BYTES = 15 * 1024**3
CORE_ARTIFACTS = (
    "local-data/integrated-execution-001/terminology.json",
    "local-data/integrated-execution-001/terminology.sqlite3",
    "local-data/integrated-execution-001/regional-directory.json",
    "local-data/workspace-redesign/delhi-directory.json",
    "local-data/pretraining-runtime/geofabrik-india/directory.json",
    "local-data/ocr/installation.json",
)
PROVENANCE = (
    "docs/PRETRAINING_ENGINEERING.md",
    "docs/knowledge/E4_EVALUATION_RESULTS.md",
    "docs/knowledge/E5_RETRIEVAL_SERVICE.md",
    "docs/knowledge/DATASET_RIGHTS_MATRIX.md",
    "data/registry/embedding-models.json",
    "local-data/pretraining-runtime/evaluation/paddle-document-pipeline.json",
)


def copy(source, target, name, dest=None):
    original = (source / name).resolve(strict=True)
    if not original.is_relative_to(source) or not original.is_file():
        raise ValueError(f"Unexpected asset path: {name}")
    result = target / (dest or name)
    result.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(original, result)


def selected(source, target, directory, select):
    base = source / directory
    for path in sorted(base.rglob("*")):
        if path.is_file() and select(path.relative_to(base)):
            copy(source, target, path.relative_to(source).as_posix())


def manifest(root):
    payload = json.loads((root / MANIFEST).read_bytes())
    if payload["schema"] != SCHEMA or not isinstance(payload["files"], dict):
        raise ValueError("Unsupported asset bundle.")
    if sum(entry["bytes"] for entry in payload["files"].values()) > MAX_BYTES:
        raise ValueError("Asset bundle is too large.")
    if len({name.casefold() for name in payload["files"]}) != len(payload["files"]):
        raise ValueError("Duplicate asset paths for Windows.")
    for name, entry in payload["files"].items():
        relative = PurePosixPath(name)
        if (relative.as_posix() != name or relative.is_absolute() or ".." in relative.parts
                or not all(re.fullmatch(r"[a-zA-Z0-9_.+ -]+", part) and not part.endswith((" ", "."))
                           and not re.fullmatch(r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", part, re.I)
                           for part in relative.parts)
                or type(entry["bytes"]) is not int or entry["bytes"] < 0
                or not re.fullmatch(r"[a-f0-9]{64}", entry["sha256"])):
            raise ValueError("Invalid asset bundle member.")
    return payload["files"]


def verify(root):
    assets = manifest(root)
    for name, expected in assets.items():
        target = (root / name).resolve(strict=True)
        if (not target.is_relative_to(root.resolve()) or target.stat().st_size != expected["bytes"]
                or file_hash(target) != expected["sha256"]):
            raise ValueError(f"Asset does not match bundle receipt: {name}")
    return len(assets)


def migrate(core, destination, ollama):
    core = core.resolve(strict=True)
    if not (core / "src/ezcare_core").is_dir():
        raise ValueError("Select the original Core repository as the read-only source.")
    config.KNOWLEDGE = core
    retrieval.ROOT = core / "data"
    index_paths = []
    projections = destination / "proofs.sqlite3"
    with closing(sqlite3.connect(projections)) as db, db:
        db.execute("CREATE TABLE proof(generation TEXT,id TEXT, packet_sha TEXT, evidence TEXT,"
                   "PRIMARY KEY(generation,id))")
        for spec, book in ((retrieval.ARCHIVE, False), (retrieval.BOOK, True)):
            index, generation = retrieval.active(spec, book=book)
            index_paths.append(index.relative_to(core).as_posix())
            copy(core, destination, index.relative_to(core).as_posix())
            copy(core, destination, index.with_name("result.json").relative_to(core).as_posix())
            copy(core, destination, f'local-data/{spec[0]}/{"active.json" if book else "reference-active.json"}')
            with readonly(index) as source:
                query = "SELECT id,packet FROM vectors" if book else "SELECT id,record FROM passages"
                for key, raw in source.execute(query):
                    item = json.loads(raw)
                    try:
                        evidence = (retrieval.validate_book if book else retrieval.validate_archive)(item, generation)
                    except (KeyError, ValueError, TypeError, OSError, IndexError):
                        continue
                    if evidence:
                        db.execute("INSERT INTO proof VALUES(?,?,?,?)",
                                   (generation, key, digest(raw.encode()), json.dumps(evidence)))
    for name in CORE_ARTIFACTS:
        copy(core, destination, name)
    directory = "local-data/pretraining-runtime/geofabrik-india"
    name = json.loads((core / directory / "directory.json").read_bytes())["file"]
    if not re.fullmatch(r"[a-f0-9]{64}\.sqlite3", name):
        raise ValueError("Invalid OpenStreetMap snapshot name.")
    copy(core, destination, f"{directory}/{name}")
    for name in PROVENANCE:
        copy(core, destination, name, f"provenance/{Path(name).name}")
    for name, (revision, _) in retrieval.MODELS.items():
        selected(core, destination, f"data/models/embeddings/{name}/{revision}",
                 lambda path: path.suffix in {".json", ".txt", ".safetensors", ".md"})
    selected(core, destination, "local-data/b1-native-runtime", lambda path: path.name in retrieval.WINDOWS_LIBRARIES)
    selected(core, destination, "local-data/ocr/tesseract",
             lambda path: (len(path.parts) == 1 and (path.name == "tesseract.exe"
                           or path.suffix == ".dll" or "licen" in path.name.casefold()))
             or path.as_posix() in {"tessdata/eng.traineddata", "tessdata/osd.traineddata", "tessdata/hin.traineddata"})
    selected(core, destination, "local-data/pretraining-runtime/paddle-models",
             lambda path: path.parts[0] in {"PP-OCRv5_mobile_det_infer", "en_PP-OCRv5_mobile_rec_infer"}
             and path.name in {"inference.json", "inference.yml", "inference.pdiparams"})
    root = "local-data/pretraining-runtime"
    copy(core, destination, f"{root}/paddle-native/runtime/vcomp140.dll")
    if ollama:
        model = f"{root}/ollama/models"
        tag = "manifests/registry.ollama.ai/library/medgemma2/e4b"
        copy(core, destination, f"{root}/ollama/ollama.exe")
        selected(core, destination, f"{root}/ollama/lib", lambda path: all(
            "cuda" not in part.lower() and "rocm" not in part.lower() for part in path.parts))
        copy(core, destination, f"{model}/{tag}")
        model_receipt = json.loads((core / model / tag).read_bytes())
        for item in [model_receipt["config"], *model_receipt["layers"]]:
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", item["digest"]):
                raise ValueError("Invalid Ollama model layer.")
            member = f'{model}/blobs/{item["digest"].replace(":", "-")}'
            copy(core, destination, member)
            if file_hash(destination / member) != item["digest"].split(":")[1]:
                raise ValueError("Ollama model layer checksum changed.")
    files = {path.relative_to(destination).as_posix(): {
        "bytes": path.stat().st_size, "sha256": file_hash(path),
    } for path in sorted(destination.rglob("*")) if path.is_file()}
    (destination / MANIFEST).write_text(json.dumps({
        "schema": SCHEMA, "scope": "private local education and discovery",
        "source_indexes": index_paths, "with_medgemma2": ollama, "files": files,
    }, indent=2), encoding="utf-8")
    verify(destination)


def unpack(bundle, target):
    with zipfile.ZipFile(bundle) as archive:
        envelope = archive.getinfo(MANIFEST)
        if envelope.file_size > 2_000_000:
            raise ValueError("Asset bundle receipt is too large.")
        (target / MANIFEST).write_bytes(archive.read(envelope))
        assets = manifest(target)
        if sorted(archive.namelist()) != sorted([MANIFEST, *assets]):
            raise ValueError("Unexpected or duplicate members in asset bundle.")
        for name, entry in assets.items():
            if archive.getinfo(name).file_size != entry["bytes"]:
                raise ValueError("Asset bundle member size mismatch.")
            output = target / name
            output.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(name) as source, output.open("wb") as dest:
                shutil.copyfileobj(source, dest)
    verify(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--from-core", type=Path)
    modes.add_argument("--install", type=Path)
    modes.add_argument("--export", type=Path)
    modes.add_argument("--verify", action="store_true")
    parser.add_argument("--include-medgemma", action="store_true")
    args = parser.parse_args()
    if args.verify:
        print(f"Verified {verify(DESTINATION)} assets.")
    elif args.export:
        verify(DESTINATION)
        with zipfile.ZipFile(args.export, "x", compression=zipfile.ZIP_STORED) as output:
            for name in [MANIFEST, *manifest(DESTINATION)]:
                output.write(DESTINATION / name, name)
        print(f"Exported private assets to {args.export}")
    else:
        if DESTINATION.exists():
            parser.error(f"An asset installation already exists at {DESTINATION}.")
        DESTINATION.parent.mkdir(parents=True, exist_ok=True)
        # Windows mkdtemp grants its restrictive ACL to descendants, even after a rename.
        # A unique directory created here inherits the destination parent's ACL instead.
        staging = DESTINATION.parent / f".assets-import-{uuid4().hex}"
        staging.mkdir()
        try:
            if args.from_core:
                migrate(args.from_core, staging, args.include_medgemma)
            else:
                unpack(args.install, staging)
            staging.rename(DESTINATION)
        finally:
            if staging.exists() and staging.resolve().parent == DESTINATION.parent.resolve():
                shutil.rmtree(staging)
        print(f"Installed private assets at {DESTINATION}")


if __name__ == "__main__":
    main()
