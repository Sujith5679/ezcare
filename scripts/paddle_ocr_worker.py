"""Run one trusted, explicitly installed PaddleOCR recognizer in its own environment."""

import contextlib
import ctypes
import hashlib
import json
import os
import sys
import sysconfig
from pathlib import Path

LANGUAGES = {"eng": "en", "hin": "devanagari", "tam": "ta"}


@contextlib.contextmanager
def recognizer(language, local_assets, cache):
    assets = local_assets / "pretraining-runtime"
    os.environ.update(
        PADDLE_PDX_CACHE_HOME=str(cache),
        PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        OMP_NUM_THREADS="2",
    )
    models = assets / "paddle-models"
    detection = "PP-OCRv5_mobile_det"
    recognition = f"{LANGUAGES[language]}_PP-OCRv5_mobile_rec"
    paths = [models / (model + "_infer") for model in (detection, recognition)]
    for model in paths:
        if not all(
            (model / name).is_file()
            for name in ("inference.json", "inference.yml", "inference.pdiparams")
        ):
            raise ValueError("Explicit local PaddleOCR weights are required.")
    native = local_assets / "b1-native-runtime"
    openmp = assets / "paddle-native/runtime/vcomp140.dll"
    with contextlib.ExitStack() as stack:
        if os.name == "nt":
            libraries = Path(sysconfig.get_path("platlib")) / "paddle/libs"
            stack.enter_context(os.add_dll_directory(str(libraries)))
        if os.name == "nt" and native.is_dir():
            stack.enter_context(os.add_dll_directory(str(native)))
        if os.name == "nt" and openmp.is_file():
            expected = "d5ef4be381928612d118ada9aa8700bd2e23d46abe1124d7ec716897cf1b2012"
            if hashlib.sha256(openmp.read_bytes()).hexdigest() != expected:
                raise ValueError("The app-local Microsoft OpenMP runtime changed.")
            stack.enter_context(os.add_dll_directory(str(openmp.parent)))
            # The Paddle wheel's Windows loader otherwise misses transitive
            # OpenMP dependencies even with the package directories registered.
            ctypes.WinDLL(str(openmp))
            for name in ("mkldnn.dll", "libiomp5md.dll", "common.dll", "phi.dll"):
                ctypes.WinDLL(str(libraries / name))
            ctypes.WinDLL(str(libraries.parent / "base/libpaddle.pyd"))
        with contextlib.redirect_stdout(sys.stderr):
            from paddleocr import PaddleOCR

            engine = PaddleOCR(
                text_detection_model_name=detection,
                text_detection_model_dir=str(paths[0]),
                text_recognition_model_name=recognition,
                text_recognition_model_dir=str(paths[1]),
                device="cpu",
                enable_mkldnn=False,
                cpu_threads=2,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
            )
        yield engine


def recognize(engine, path):
    with contextlib.redirect_stdout(sys.stderr):
        result = next(iter(engine.predict(path)))
    return [
        {"text": text, "confidence": float(score), "bbox": [int(v) for v in box]}
        for text, score, box in zip(
            result["rec_texts"], result["rec_scores"], result["rec_boxes"], strict=True
        )
    ]


if __name__ == "__main__":

    def offline(event, _args):
        if event.startswith("socket."):
            raise PermissionError("Document OCR uses local models exclusively.")

    sys.addaudithook(offline)
    try:
        path = sys.argv[1]
        with recognizer(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])) as engine:
            incoming = sys.stdin.buffer if path == "--stream" else (json.dumps(path).encode(),)
            for position, raw in enumerate(incoming):
                if position >= 6 or len(raw) > 8192:
                    raise ValueError("Page budget exceeded.")
                rows = recognize(engine, json.loads(raw))
                print(json.dumps(rows, ensure_ascii=True, allow_nan=False), flush=True)
    except Exception as exc:
        print(type(exc).__name__, file=sys.stderr)
        raise SystemExit(1) from None
