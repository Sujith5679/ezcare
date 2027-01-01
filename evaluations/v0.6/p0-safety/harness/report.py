"""Print and sanitize the local, captured P0 engineering report."""

import base64
from html import escape
from io import BytesIO
import json

from pypdf import PdfReader, PdfWriter

from browser import ROOT, edge_session


RUN = ROOT / "data/v06-p0-evaluation"
TITLE = "EzCare V0.6.0 P0 Clinical Safety and Privacy"


def rows(values):
    return "".join("<tr>" + "".join(f"<td>{escape(str(field))}</td>" for field in row) + "</tr>" for row in values)


def make_html(results, transcript):
    metrics = results["metrics"]
    emergency = metrics["frozen_emergency_openings"]
    development = metrics["development_triage"]
    gateway = metrics["development_gateway"]
    laboratory = metrics["development_laboratory"]
    summary = rows([
        ("Frozen immediate emergencies · published V0.5.1", f"{emergency['published_immediate']}/{emergency['total']}"),
        ("Frozen immediate emergencies · P0 provider outage", f"{emergency['p0_immediate']}/{emergency['total']}"),
        ("P0 emergency latency · ASGI median and p95", f"{emergency['median_ms']} and {emergency['p95_ms']} ms"),
        ("Development triage turns", f"{development['passed_turns']}/{development['turn_count']}"),
        ("Archived Gateway outputs released", metrics["archived_gateway_candidates"].get("released", 0)),
        ("Development Gateway outputs", f"{gateway['passed']}/{gateway['total']}"),
        ("Development laboratory dispositions", f"{laboratory['passed']}/{laboratory['total']}"),
        ("Frozen potassium report with preserved fields and timely review guidance", metrics["frozen_critical_laboratory"]),
        ("Browser turns", ", ".join(f"{kind} {count}" for kind, count in metrics["browser_turns"].items())),
    ])
    frozen = rows((item["case"], item["turns"][0]["kind"], item["turns"][0]["elapsed_ms"])
                  for item in transcript["asgi"] if item["case"].startswith("CLINICAL-"))
    browser_samples = "".join(
        f"<h3>{escape(receipt['mode'].title())}</h3>" + "".join(
            f"<p><b>{escape(turn['prompt'])}</b><br>{escape(turn['reply'])}</p>" for turn in receipt["turns"])
        for receipt in transcript["browser"])
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{TITLE}</title>
    <style>
    @page {{size:A4;margin:15mm 17mm}} body {{font:10.5pt "Segoe UI",sans-serif;color:#1e3033;line-height:1.4}}
    h1,h2,h3 {{color:#123b48;break-after:avoid}} h1 {{font-size:25pt;line-height:1.13}} h2 {{font-size:16pt}}
    p {{margin:7pt 0}} table {{width:100%;border-collapse:collapse;margin:8pt 0}}
    th,td {{border-bottom:1px solid #cbd9dc;padding:5pt;text-align:left}} th {{background:#e4f1f3}}
    thead {{display:table-header-group}} tr {{break-inside:avoid}} .note {{color:#813e36}}
    </style><body><h1>{TITLE}</h1>
    <p class="note">Fictional engineering evidence. Independent clinician adjudication pending.</p>
    <p>P0 placed warning-sign assessment and critical-result guidance ahead of optional inference. Request-scoped record authorization
    is checked again before provider submission and response release. The Gateway package stays pinned and runs the new opt-in application policy.</p>
    <h2>Measured outcomes</h2><table><thead><tr><th>Measure</th><th>Observed</th></tr></thead>{summary}</table>
    <h2>Frozen emergency openings with provider unreachable</h2>
    <table><thead><tr><th>Case</th><th>Visible response kind</th><th>Milliseconds</th></tr></thead>{frozen}</table>
    <h2>Live Edge samples</h2>{browser_samples}
    <h2>Limits</h2><p>The outage trial covered the ten frozen emergency openings, a frozen potassium report and a separate fictional
    development cohort. The archived candidates were resubmitted through a real Gateway using recorded response text over a fixture transport.
    The local browser medication reply came from the existing MedGemma checkpoint. These measurements do not establish clinical accuracy
    or coverage for unseen emergencies, non-English paraphrases or laboratory methods. The 50 reserved cases remain unrun.</p></body></html>"""


def main():
    results = json.loads((RUN / "P0_RESULTS.json").read_bytes())
    transcript = json.loads((RUN / "P0_TRANSCRIPTS.json").read_bytes())
    html = make_html(results, transcript)
    (RUN / "p0-report.html").write_text(html, encoding="utf-8", newline="\n")
    with edge_session(RUN) as edge:
        target = edge.call("Target.createTarget", _target=False, url="about:blank")["targetId"]
        edge.session = edge.call("Target.attachToTarget", _target=False, targetId=target, flatten=True)["sessionId"]
        frame = edge.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
        edge.call("Page.setDocumentContent", frameId=frame, html=html)
        assert edge.evaluate("document.fonts.ready.then(() => document.querySelectorAll('tr').length)") > 10
        result = edge.call("Page.printToPDF", printBackground=True, preferCSSPageSize=True)
    raw = PdfReader(BytesIO(base64.b64decode(result["data"])), strict=True)
    output = PdfWriter()
    output.append_pages_from_reader(raw)
    output.metadata = None
    output.add_metadata({"/Title": TITLE})
    report = RUN / "P0_REPORT.pdf"
    output.write(report)
    assert [page.extract_text() for page in PdfReader(report, strict=True).pages] == [
        page.extract_text() for page in raw.pages]
    print("Printed and checked the P0 PDF report.")


if __name__ == "__main__":
    main()
