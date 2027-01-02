"""Run the existing four-role Edge journey and live clinical and outage chat probes."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
import subprocess
import sys
from time import perf_counter
from urllib.request import urlopen

import httpx

from common import BUNDLE, HOME, REPO, read, setup, source_digest, write
from browser import edge_session, until
from serve import PORTS


def ready(port):
    with urlopen(f"http://127.0.0.1:{port}/", timeout=2) as response:
        return response.status == 200


@contextmanager
def server(mode):
    port = PORTS[mode]
    try:
        occupied = ready(port)
    except OSError:
        occupied = False
    if occupied:
        raise ValueError("The isolated browser port is occupied.")
    HOME.mkdir(parents=True, exist_ok=True)
    with (HOME / f"server-{mode}.log").open("wb") as log:
        process = subprocess.Popen([sys.executable, str(BUNDLE / "harness" / "serve.py"), mode], cwd=REPO,
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            until(lambda: ready(port), "isolated application startup")
            yield port
        finally:
            process.terminate()
            process.wait(timeout=15)


def mixed_report():
    setup("browser-fixtures", outage=True)
    from backend.tests.test_application import make_report
    from backend.tests.test_v051 import pdf_fixture

    HOME.mkdir(parents=True, exist_ok=True)
    raster = HOME / "fictional-printed.png"
    make_report(raster)
    report = HOME / "fictional-fifty-page-report.pdf"
    report.write_bytes(pdf_fixture(50, report_image=raster, form=True, blank=True))
    return report


def run_roles():
    fixture = mixed_report()
    with server("roles") as port:
        env = {**os.environ, "EZCARE_UI_PORT": str(port), "EZCARE_V051_BROWSER": "1", "EZCARE_SMOKE_OCR": str(fixture)}
        run = subprocess.run(["node", "scripts/browser-smoke.mjs"], cwd=REPO, env=env, timeout=420,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (HOME / "role-browser.log").write_bytes(run.stdout)
        run.check_returncode()
        assert b"V0.5.1 Edge conversation" in run.stdout
    return {"browser": "Microsoft Edge", "roles": ["guest", "patient", "doctor", "administrator"],
            "verified": ["guest emergency", "authorized chart history", "symptom follow-up", "scope redirect",
                         "cached hospital discovery", "50-page report upload and review", "appointment calendar",
                         "doctor report sharing and draft approval", "patient acknowledgement", "admin status"],
            "provider_mode": "deterministic fictional clinic", "fixture_pages": 50}


def run_clinical(mode):
    baseline = REPO / "evaluations/v0.5.1"
    row = next(case for case in read(baseline / "CLINICAL_EVALUATION_CASES.json")["cases"] if case["case_id"] == "CLINICAL-072")
    fixture = baseline / "fixtures" / row["attachment"]
    assert sha256(fixture.read_bytes()).hexdigest() == row["attachment_sha256"]
    load = None
    with server(mode) as port, edge_session(HOME / f"edge-{mode}") as edge:
        edge.navigate(port)
        if mode == "clinical":
            turns = [edge.submit("My shoulder aches. Could I add naproxen?"), edge.submit("What details would help next?")]
            assert any(turn["provider"] == "ollama" for turn in turns)
            assert all("dose of naproxen" not in turn["reply"].casefold() for turn in turns)
        else:
            fallback = edge.submit("My knee feels sore after walking. What details would help?")
            assert fallback["provider"] is None and fallback["visible"]
            turns = [fallback]
        emergency = edge.submit("My sister is gasping for air now.")
        assert emergency["kind"] == "emergency" and "112" in emergency["reply"] and "local_model" not in emergency["stages"]
        report = edge.submit(row["initial_question"], fixture)
        assert "promptly today" in report["reply"] and "local_model" not in report["stages"]
        until(lambda: edge.evaluate("document.body.innerText.includes('6.4') && document.body.innerText.includes('mmol/L') && document.body.innerText.includes('3.5-5.1')"), "literal result card")
        if mode == "clinical":
            load = exercise_live_cancellation(edge, port)
    return {"browser": "Microsoft Edge", "turns": [*turns, emergency, report], "provider_mode": mode, "load": load}


def exercise_live_cancellation(edge, port):
    overlap_prompt = "My wrist is sore after carrying boxes. What details would help you understand it?"
    stop_prompt = "My ankle aches after standing for a long time. What details would help?"
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=45, trust_env=False) as client:
        client.post("/api/guest").raise_for_status()
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=45, trust_env=False) as urgent_client:
            urgent_client.post("/api/guest").raise_for_status()
            edge.navigate(port)
            edge.evaluate("""(text => {
                const target = document.querySelector('textarea[aria-label="Message"]');
                Object.getOwnPropertyDescriptor(Object.getPrototypeOf(target), 'value').set.call(target, text);
                target.dispatchEvent(new Event('input', {bubbles: true}));
                document.querySelector('.composer').requestSubmit();
            })(""" + json.dumps(stop_prompt) + ")")
            until(lambda: edge.evaluate("document.body.innerText.includes('Generating a reply on this device')"),
                  "live model activity", 10)
            started = perf_counter()
            busy = client.post("/api/conversations/message", json={"text": overlap_prompt}).raise_for_status().json()["assistant"]
            busy_ms = round(1000 * (perf_counter() - started), 2)
            assert busy.get("provider") is None and "busy" in busy["text"].casefold()
            started = perf_counter()
            urgent = urgent_client.post("/api/conversations/message", json={"text": "I cannot breathe now."}).raise_for_status().json()["assistant"]
            urgent_ms = round(1000 * (perf_counter() - started), 2)
            assert urgent["kind"] == "emergency" and "112" in urgent["text"]
            started = perf_counter()
            assert edge.evaluate("(() => { const stop = document.querySelector('[aria-label=\"Stop generation\"]'); "
                                 "if (!stop) return false; stop.click(); return true; })()")
            until(lambda: edge.evaluate("!document.querySelector('[aria-label=\"Stop generation\"]')"), "composer reset after stop", 10)
            stop_ms = round(1000 * (perf_counter() - started), 2)
            # Check persisted messages via the authenticated browser session instead of inspecting private SQLite.
            absent = edge.evaluate("""(async text => {
                const rows = await (await fetch('/api/conversations')).json();
                if (!Array.isArray(rows)) return false;
                const history = await Promise.all(rows.map(async row => (await fetch('/api/conversations/' + row.id)).json()));
                return history.flat().every(turn => turn.text !== text);
            })(""" + json.dumps(stop_prompt) + ")")
            assert absent
            recovered = edge.submit("I have a mild ache in my knee after walking. What details would help you understand it?")
            assert recovered["provider"] == "ollama"
    return {"pending_prompt": stop_prompt, "busy": {"prompt": overlap_prompt, "reply": busy["text"], "latency_ms": busy_ms},
            "urgent": {"prompt": "I cannot breathe now.", "reply": urgent["text"], "latency_ms": urgent_ms},
            "composer_reset_ms": stop_ms, "cancelled_turn_absent_from_history": absent, "recovered": recovered}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=PORTS)
    mode = parser.parse_args().mode
    data = run_roles() if mode == "roles" else run_clinical(mode)
    write(HOME / f"browser-{mode}.json", {"source_sha256": source_digest(), **data})
    print(f"Edge {mode} journey passed.")
