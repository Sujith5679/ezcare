"""Run the application regression suites and production build into private logs."""

import argparse
from pathlib import Path
import re
import subprocess
import sys

from common import HOME, REPO, source_digest, write


def run(cwd, command, log, count=None):
    result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", timeout=600)
    (HOME / f"{log}.log").write_text(result.stdout, encoding="utf-8")
    result.check_returncode()
    print(f"{log} passed", flush=True)
    return int(re.search(count, result.stdout)[1]) if count else "passed"


def main(gateway):
    HOME.mkdir(parents=True, exist_ok=True)
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    frontend = REPO / "frontend"
    pytest = ["-m", "pytest", "-q", "-p", "no:cacheprovider"]
    gateway_python = gateway / (".venv/Scripts/python.exe" if sys.platform == "win32" else ".venv/bin/python")
    assert gateway_python.is_file()
    receipt = {"backend_passed": run(REPO, [sys.executable, *pytest, "backend/tests"], "backend-tests", r"(\d+) passed"),
               "frontend_passed": run(frontend, [npm, "test"], "frontend-tests", r"pass\s+(\d+)"),
               "production_build": run(frontend, [npm, "run", "build"], "frontend-build"),
               "gateway_passed": run(gateway, [str(gateway_python), *pytest], "gateway-tests", r"(\d+) passed"),
               "dependency_consistency": run(REPO, [sys.executable, "-m", "pip", "check"], "pip-check"),
               "application_source_sha256": source_digest()}
    write(HOME / "verification.json", receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-checkout", type=Path, default=REPO.parent / "ezcare gateway")
    main(parser.parse_args().gateway_checkout.resolve())
