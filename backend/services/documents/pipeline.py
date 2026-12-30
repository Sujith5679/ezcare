"""Bounded parser dispatch; no document text in exceptions/logs and no provider access."""

import asyncio
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from .resources import MemoryJob, worker_environment
from .contracts import Extraction
from .limits import DocumentError
from ... import config

PROCESSING_SECONDS = 54


async def extract(path: Path, mime: str, *, language=None) -> Extraction:
    environment = worker_environment(path.parent)
    environment.update(OMP_NUM_THREADS="2", TEMP=str(path.parent), TMP=str(path.parent),
                       EZCARE_OCR_ASSETS=str(config.KNOWLEDGE))
    if config.OCR.is_file():
        environment["EZCARE_TESSERACT_PATH"] = str(config.OCR)
    if language == "hi":
        environment.update(EZCARE_OCR_ENGINE="tesseract", EZCARE_OCR_LANGUAGES="eng+hin")
    elif language == "ta":
        environment.update(EZCARE_OCR_ENGINE="tesseract", EZCARE_OCR_LANGUAGES="tam+eng")
        optional = config.DATA / "ocr-tamil"
        if all((optional / f"{code}.traineddata").is_file() for code in ("tam", "eng", "osd")):
            environment.setdefault("TESSDATA_PREFIX", str(optional))
    process = subprocess.Popen(
        [sys.executable, "-m", "backend.services.documents.worker", str(path), mime],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=environment,
        start_new_session=os.name != "nt",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    job = None
    try:
        if os.name == "nt":
            job = MemoryJob(process, 2 * 1024**3)
        # POSIX workers apply rlimits before parsing and inherit those limits in
        # OCR children. The new session allows cancellation to retire the group.
        async with asyncio.timeout(PROCESSING_SECONDS):
            output, _ = await asyncio.to_thread(process.communicate, b"run\n")
        if len(output) > 1_500_000:
            raise DocumentError("output_limit")
        if process.returncode:
            code = "ocr_failure"
            if len(output) <= 1024:
                try:
                    code = json.loads(output).get("error", code)
                except (ValueError, AttributeError):
                    pass
            raise DocumentError(code if isinstance(code, str) else "ocr_failure")
        return Extraction.model_validate_json(output)
    finally:
        if job:
            job.close()
        if os.name != "nt":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if process.poll() is None:
            process.kill()
        await asyncio.to_thread(process.wait)
