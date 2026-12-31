"""Bounded parser dispatch; no document text in exceptions/logs and no provider access."""

import asyncio
import json
import os
import re
import signal
import subprocess
import sys
from pathlib import Path
from threading import BoundedSemaphore

from .resources import MemoryJob, worker_environment
from .contracts import Extraction
from .limits import MAX_PAGES, MAX_WIRE_BYTES, OCR_SECONDS, PDF_SECONDS, REPORT_WORKERS, UPLOAD_MIB, DocumentError
from pydantic import ValidationError
from ... import config
from ..chat_progress import activity

PROCESSING_SECONDS = 54
worker_slots = BoundedSemaphore(REPORT_WORKERS)


async def extract(path: Path, mime: str, *, language=None) -> Extraction:
    if not worker_slots.acquire(blocking=False):
        raise DocumentError("worker_busy")
    try:
        return await _extract(path, mime, language=language)
    finally:
        worker_slots.release()


async def _extract(path: Path, mime: str, *, language=None) -> Extraction:
    environment = worker_environment(path.parent)
    environment.update(OMP_NUM_THREADS="2", TEMP=str(path.parent), TMP=str(path.parent),
                       EZCARE_OCR_ASSETS=str(config.KNOWLEDGE), EZCARE_REPORT_PAGES=str(MAX_PAGES),
                       EZCARE_REPORT_FILE_MIB=str(UPLOAD_MIB), EZCARE_REPORT_PDF_SECONDS=str(PDF_SECONDS),
                       EZCARE_REPORT_OCR_SECONDS=str(OCR_SECONDS))
    if config.OCR.is_file():
        environment["EZCARE_TESSERACT_PATH"] = str(config.OCR)
    if language == "hi":
        environment.update(EZCARE_OCR_ENGINE="tesseract", EZCARE_OCR_LANGUAGES="eng+hin")
    elif language == "ta":
        environment.update(EZCARE_OCR_ENGINE="tesseract", EZCARE_OCR_LANGUAGES="tam+eng")
        optional = config.DATA / "ocr-tamil"
        if all((optional / f"{code}.traineddata").is_file() for code in ("tam", "eng", "osd")):
            environment.setdefault("TESSDATA_PREFIX", str(optional))
    try:
        process = subprocess.Popen(
            [sys.executable, "-m", "backend.services.documents.worker", str(path), mime],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment,
            start_new_session=os.name != "nt",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except OSError:
        raise DocumentError("worker_unavailable") from None
    job = None
    feedback = None
    try:
        if os.name == "nt":
            try:
                job = MemoryJob(process, 2 * 1024**3)
            except RuntimeError:
                raise DocumentError("worker_unavailable") from None
        # POSIX workers apply rlimits before parsing and inherit those limits in
        # OCR children. The new session allows cancellation to retire the group.
        loop = asyncio.get_running_loop()

        def read_feedback():
            while line := process.stderr.readline(160):
                match = re.fullmatch(rb"EZCARE_PAGE (read|ocr) (\d{1,3}) (\d{1,3})\s*", line)
                if match:
                    phase, page, total = (group.decode("ascii") for group in match.groups())
                    loop.call_soon_threadsafe(activity, f"report:{phase}:{page}:{total}")

        feedback = asyncio.create_task(asyncio.to_thread(read_feedback))
        process.stdin.write(b"run\n")
        process.stdin.close()
        timeout = PDF_SECONDS if mime == "application/pdf" else PROCESSING_SECONDS
        async with asyncio.timeout(timeout):
            output = await asyncio.to_thread(process.stdout.read, MAX_WIRE_BYTES + 1)
            if len(output) <= MAX_WIRE_BYTES:
                await asyncio.to_thread(process.wait)
        if len(output) > MAX_WIRE_BYTES:
            raise DocumentError("output_limit")
        if process.returncode:
            code = "resource_limit" if not output else "invalid_output"
            if len(output) <= 1024:
                try:
                    code = json.loads(output).get("error", code)
                except (ValueError, AttributeError):
                    pass
            raise DocumentError(code if isinstance(code, str) else "ocr_failure")
        try:
            return Extraction.model_validate_json(output)
        except ValidationError:
            raise DocumentError("invalid_output") from None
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
        if feedback is not None:
            await feedback
        process.stdout.close()
        process.stderr.close()
