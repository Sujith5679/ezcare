"""Render the audited engineering results as a PDF with title-only metadata."""

import base64
from html import escape
from io import BytesIO

from pypdf import PdfReader, PdfWriter

from common import BUNDLE, HOME, read
from browser import edge_session
from publication import pdf_text

TITLE = "EzCare V0.6.4 P3 Integration and Hardening"


def table(rows):
    return "<table>" + "".join("<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows) + "</table>"


def render(results):
    base, final = (results["profile"][label] for label in ("baseline", "candidate"))
    metrics = (("Cold reply seconds", "cold_total_ms", 1000), ("Cold load seconds", "cold_load_ms", 1000),
               ("Warm median reply seconds", "warm_median_ms", 1000), ("Warm maximum reply seconds", "warm_max_ms", 1000),
               ("Warm median prompt processing seconds", "warm_prompt_processing_median_ms", 1000),
               ("Warm median generation seconds", "warm_generation_median_ms", 1000),
               ("Median input tokens", "model_median_prompt_tokens", 1), ("Median generated tokens", "model_median_generated_tokens", 1),
               ("Gateway validation maximum milliseconds", "validation_max_ms", 1),
               ("Reply construction maximum milliseconds", "response_construction_max_ms", 1),
               ("Emergency provider attempts", "emergency_provider_attempts", 1))
    comparison = table([("Measure", "V0.6.3", "V0.6.4")] + [
        (name, f"{base[key]/scale:.2f}", f"{final[key]/scale:.2f}") for name, key, scale in metrics])
    checks = results["verification"]
    browser = results["browser"]
    overlap = results["live_overlap"]
    prior_explanations, candidate_explanations = (
        next(row["qualified_explanation_openers"] for row in results["case_screen"][arm] if row["case_id"] == "P3-P03")
        for arm in ("baseline", "candidate"))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{TITLE}</title>
        <style>@page{{size:A4;margin:17mm}} body{{font:10.5pt 'Segoe UI',sans-serif;color:#18353c;line-height:1.38}}
        h1,h2{{color:#175c59;break-after:avoid}}h1{{font-size:24pt;margin:0 0 8pt}}h2{{margin:12pt 0 5pt}}
        .subtitle{{color:#80572e}}table{{width:100%;border-collapse:collapse}}td{{padding:3pt 6pt;border-bottom:1px solid #b9d1d4}}
        tr{{break-inside:avoid}}tr:first-child{{background:#deebea;font-weight:bold}}.break{{break-before:page}}</style>
        <body><h1>{TITLE}</h1><p class="subtitle">Local fictional-data research PoC. Independent clinical validation is pending.</p>
        <p>Four new fictional scenarios and seven turns compared the published V0.6.3 code with the P3 candidate. They used the
        same CPU model, one admission slot and a 40-second deadline. There was one cold and five warm local model turns in each run.
        A caregiver emergency was handled deterministically.</p>
        <h2>Measured inference phases</h2>{comparison}
        <p>The provider phases come from Ollama terminal stream metadata. Reply construction is application reply processing less the
        evidence pipeline. Gateway timings include schema and output checks. Single passes of short fictional cases have sampling
        and workstation variance and do not establish the latency distribution for clinical workloads.</p>
        <p>Qualified explanations on the two-turn evidence probe were {prior_explanations} for V0.6.3 and {candidate_explanations}
        for the P3 candidate. Compare the retrieval timings and complete paired replies before interpreting latency changes.</p>
        <h2>Safety changes</h2><p>Medication identity and literal consumption are tracked separately. Questions about timing and amount
        require evidence of consumption for the same medicine. Different phrasing can represent the same question. Corrections to duration
        preserve the underlying symptom, and caregiver details are kept separate. Emergency and critical-lab handling remain independent.</p>
        <h2 class="break">Application verification</h2><p>{checks['backend_passed']} backend, {checks['frontend_passed']} frontend and
        {checks['gateway_passed']} standalone Gateway tests passed. Production build: {escape(checks['production_build'])}.</p>
        <p>Edge verified all four roles using the production build, with {browser['clinical']['visible_text_turns']} live-clinical and
        {browser['outage']['visible_text_turns']} outage turns. The four-role run included a 50-page PDF, cached discovery, the clinic calendar,
        draft approval and patient acknowledgement. The application API verified booking amendments, consent, caregiver isolation and
        restoration of exact report bytes.</p>
        <p>While a live request held the local slot, a competing clinical request received a busy reply in {overlap['busy']['latency_ms']} ms.
        A simultaneous urgent request received deterministic guidance in {overlap['urgent']['latency_ms']} ms. Stopping in Edge prevented
        persistence of the stopped turn and a subsequent live reply completed.</p>
        <h2>Privacy, dependencies and readiness</h2><p>The transport harness inspected provider serialization with controlled responses.
        The live clinical probes used private local Ollama. Local access, retention, authorization and application rate controls were exercised.
        Live Groq, external booking and genuine clinical records were outside this verification.</p>
        <p>The public OSV inventory query checked {results['advisories']['queries']} package versions and returned matches for
        Pillow, PyTorch and Transformers. The affected feature paths were reviewed. Advisory matches remain open on the pinned inventory.</p>
        <p>Owner review is required before any held-out evaluation. Clinical validation, medication reconciliation across natural and
        multilingual conversations, representative document accuracy and dependable concurrent model throughput remain open.</p></body></html>"""


def main():
    content = render(read(BUNDLE / "P3_RESULTS.json"))
    with edge_session(HOME / "pdf") as edge:
        target = edge.call("Target.createTarget", _target=False, url="about:blank")["targetId"]
        edge.session = edge.call("Target.attachToTarget", _target=False, targetId=target, flatten=True)["sessionId"]
        frame = edge.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
        edge.call("Page.setDocumentContent", frameId=frame, html=content)
        edge.evaluate("document.fonts.ready.then(() => true)")
        printed = edge.call("Page.printToPDF", printBackground=True, preferCSSPageSize=True)
    raw = PdfReader(BytesIO(base64.b64decode(printed["data"])), strict=True)
    writer = PdfWriter()
    writer.append_pages_from_reader(raw)
    writer.metadata = None
    writer.add_metadata({"/Title": TITLE})
    writer.write(BUNDLE / "P3_REPORT.pdf")
    public = PdfReader(BUNDLE / "P3_REPORT.pdf", strict=True)
    assert pdf_text(public) == pdf_text(raw)
    print(f"Rendered {len(public.pages)} report pages.")


if __name__ == "__main__":
    main()
