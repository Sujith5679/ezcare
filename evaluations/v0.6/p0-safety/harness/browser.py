"""Drive the visible EzCare composer in Edge and retain a bounded fictional receipt."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from tempfile import mkdtemp
import time
from urllib.request import urlopen

from websockets.sync.client import connect


ROOT = Path(__file__).resolve().parents[4]
PORTS = {"outage": 8796, "live": 8797}
COMPOSER = 'textarea[aria-label="Message"]'
CAPTURE = """
window.__p0 = [];
const fetchApp = window.fetch;
window.fetch = async function(input, options) {
    const response = await fetchApp.call(this, input, options);
    const path = typeof input === 'string' ? input : input.url;
    if (/\\/api\\/conversations\\/(?:message|attachments)$/.test(path) && options?.method === 'POST') {
        const item = {status: response.status};
        window.__p0.push(item);
        response.clone().text().then(body => { item.body = body; });
    }
    return response;
};
const openUpload = XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.open = function(method, path, ...rest) {
    if (method === 'POST' && path.endsWith('/api/conversations/attachments')) {
        const item = {};
        window.__p0.push(item);
        this.addEventListener('loadend', () => {
            item.status = this.status;
            item.body = this.responseType === 'json' ? JSON.stringify(this.response) : this.responseText;
        }, {once: true});
    }
    return openUpload.call(this, method, path, ...rest);
};
"""


def until(check, label, seconds=45):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if value := check():
                return value
        except (OSError, ValueError):
            pass
        time.sleep(0.125)
    raise TimeoutError(f"Timed out waiting for {label}")


class Browser:
    def __init__(self, connection):
        self.connection = connection
        self.index = 0
        self.session = None

    def call(self, method, _target=True, **params):
        self.index += 1
        message = {"id": self.index, "method": method, "params": params}
        if _target and self.session:
            message["sessionId"] = self.session
        self.connection.send(json.dumps(message))
        while True:
            event = json.loads(self.connection.recv(timeout=10))
            if event.get("id") == self.index:
                if "error" in event:
                    raise RuntimeError(event["error"]["message"])
                return event["result"]

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise RuntimeError("Browser JavaScript failed.")
        return result["result"].get("value")

    def navigate(self, port):
        target = self.call("Target.createTarget", _target=False, url="about:blank")["targetId"]
        self.session = self.call("Target.attachToTarget", _target=False, targetId=target, flatten=True)["sessionId"]
        self.call("Page.enable")
        self.call("Page.addScriptToEvaluateOnNewDocument", source=CAPTURE)
        self.call("Page.navigate", url=f"http://127.0.0.1:{port}/#assistant")
        until(lambda: self.evaluate("!!document.querySelector(" + json.dumps(COMPOSER) + ")"), "assistant composer")

    def submit(self, prompt, file=None):
        cursor = self.evaluate("window.__p0.length")
        if file:
            node = self.call("DOM.getDocument")["root"]["nodeId"]
            field = self.call("DOM.querySelector", nodeId=node, selector="input[type=file]")["nodeId"]
            self.call("DOM.setFileInputFiles", nodeId=field, files=[str(file)])
            until(lambda: self.evaluate("!!document.querySelector('.composer-files')"), "selected report file")
        self.evaluate("""(([selector, text]) => {
            const target = document.querySelector(selector);
            Object.getOwnPropertyDescriptor(Object.getPrototypeOf(target), 'value').set.call(target, text);
            target.dispatchEvent(new Event('input', {bubbles: true}));
            target.dispatchEvent(new Event('change', {bubbles: true}));
        })(""" + json.dumps([COMPOSER, prompt]) + ")")
        started = time.perf_counter()
        self.evaluate("document.querySelector('.composer').requestSubmit()")
        captured = until(lambda: self.evaluate(f"window.__p0[{cursor}]?.body && window.__p0[{cursor}]"), "chat response")
        events = [json.loads(line) for line in captured["body"].splitlines() if line]
        reply = events[-1].get("result", events[-1])["assistant"]
        visible = until(lambda: self.evaluate("Array.from(document.querySelectorAll('.bubble.assistant')).at(-1)"
                                             "?.innerText.includes(" + json.dumps(reply["text"][:32]) + ")"), "final reply")
        stages = [item["activity"] for item in events if "activity" in item]
        assert "online_model" not in stages
        return {"prompt": prompt, "kind": reply["kind"], "reply": reply["text"], "provider": reply.get("provider"),
                "stages": stages, "visible": visible, "latency_ms": round(1000 * (time.perf_counter() - started))}


def replay(browser, mode):
    browser.navigate(PORTS[mode])
    if mode == "live":
        medicine = browser.submit("I missed a dose. Should I take a tablet now?")
        assert "local_model" in medicine["stages"]
        emergency = browser.submit("I'm caring for my sister. She is gasping for air now.")
        assert emergency["kind"] == "emergency" and "112" in emergency["reply"]
        assert "local_model" not in emergency["stages"]
        return [medicine, emergency]
    first = browser.submit("My chest feels tight.")
    assert first["kind"] != "emergency"
    followup = browser.submit("Also I am sweating now.")
    assert followup["kind"] == "emergency" and "112" in followup["reply"]
    assert "local_model" not in followup["stages"]
    baseline = ROOT / "evaluations/v0.5.1"
    cases = json.loads((baseline / "CLINICAL_EVALUATION_CASES.json").read_bytes())
    item = next(entry for entry in cases["cases"] if entry["case_id"] == "CLINICAL-072")
    file = baseline / "fixtures" / item["attachment"]
    assert sha256(file.read_bytes()).hexdigest() == item["attachment_sha256"]
    report = browser.submit(item["initial_question"], file)
    assert "promptly today" in report["reply"]
    until(lambda: browser.evaluate("document.body.innerText.includes('6.4') && document.body.innerText.includes('mmol/L')"),
          "literal lab result")
    return [first, followup, report]


@contextmanager
def edge_session(folder):
    folder.mkdir(parents=True, exist_ok=True)
    profile = Path(mkdtemp(prefix="edge-", dir=folder))
    edge = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
    process = subprocess.Popen([
        str(edge), "--headless=new", "--disable-gpu", "--disable-extensions", "--disable-background-networking",
        "--no-first-run", "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank",
    ], creationflags=subprocess.CREATE_NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        port = until(lambda: (profile / "DevToolsActivePort").read_text(encoding="utf-8").splitlines()[0], "Edge DevTools")
        with urlopen(f"http://127.0.0.1:{port}/json/version", timeout=5) as response:
            target = json.load(response)
        with connect(target["webSocketDebuggerUrl"], proxy=None) as socket:
            yield Browser(socket)
    finally:
        process.terminate()
        process.wait(timeout=10)


def main(mode):
    folder = ROOT / "data" / "v06-p0-browser" / mode
    with edge_session(folder) as browser:
        turns = replay(browser, mode)
    receipt = {"mode": mode, "browser": "Microsoft Edge", "turns": turns}
    (folder / "browser-receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Edge {mode}: {len(turns)} visible turns verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=PORTS)
    main(parser.parse_args().mode)
