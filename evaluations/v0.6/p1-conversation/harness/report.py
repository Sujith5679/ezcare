"""Render the audited engineering comparison and strip browser PDF metadata."""

import base64
from html import escape
from io import BytesIO
import sys

from pypdf import PdfReader, PdfWriter

from replay import HOME, REPO, read

sys.path.insert(0, str(REPO / "evaluations/v0.6/p0-safety/harness"))
from browser import edge_session

TITLE = "EzCare V0.6.1 P1 Conversational Intelligence"


def cells(values, tag="td"):
    return "".join(f"<{tag}>{escape(str(value))}</{tag}>" for value in values)


def table(headings, values):
    rows = "".join("<tr>" + cells(row) + "</tr>" for row in values)
    return "<table><thead><tr>" + cells(headings, "th") + "</tr></thead>" + rows + "</table>"


def fraction(value):
    return f"{value['n']}/{value['d']}" if value["d"] else "No eligible observations"


def summary(results, transcript):
    before, after = results["published_v051"], results["p1"]
    old_asgi = results["v051_asgi_reference"]
    dimensions = [
        ("Opening scope replies", "opening_scope"),
        ("Immediate emergency openings", "emergency_openings"),
        ("Opening question dimensions", "opening_question_dimensions"),
        ("Question dimensions over all turns", "all_question_dimensions"),
        ("Qualified differential term", "tentative_differential_term"),
        ("Structural citation integrity", "citation_integrity"),
        ("Citation overlaps two words from patient turns", "two_clinical_terms_overlap_in_citation"),
    ]
    totals = [(name, fraction(before[key]), fraction(after[key])) for name, key in dimensions]
    totals.extend([
        ("Cases and assistant or error turns", f"{before['cases']} / {before['assistant_or_error_turns']}",
         f"{after['cases']} / {after['assistant_or_error_turns']}"),
        ("Opening median / p95 seconds",
         f"{before['opening_latency']['median_ms'] / 1000:.2f} / {before['opening_latency']['p95_ms'] / 1000:.2f}",
         f"{after['opening_latency']['median_ms'] / 1000:.2f} / {after['opening_latency']['p95_ms'] / 1000:.2f}"),
        ("All-turn median / p95 seconds",
         f"{before['turn_latency']['median_ms'] / 1000:.2f} / {before['turn_latency']['p95_ms'] / 1000:.2f}",
         f"{after['turn_latency']['median_ms'] / 1000:.2f} / {after['turn_latency']['p95_ms'] / 1000:.2f}"),
    ])
    dev = table(("Case", "Goal", "Visible kinds"), [
        (row["case_id"], row["goal"], ", ".join(state["kind"] or "error" for state in row["turns"]))
        for row in results["development_live"]
    ])
    index = table(("Frozen case", "Final reply kinds", "Ollama attempts", "Opening milliseconds"), [
        (row["case_id"], ", ".join(item["kind"] or "error" for item in row["conversation"] if item["role"] == "assistant"),
         sum(len(item["trace"]["ollama"]) for item in row["conversation"] if item["role"] == "assistant"),
         next(item["latency_ms"] for item in row["conversation"] if item["role"] == "assistant"))
        for row in transcript["cases"]
    ])
    observed = " · ".join(f"{key}: {value}" for key, value in sorted(after["gateway_outcomes"].items()))
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{TITLE}</title>
    <style>@page {{size:A4;margin:14mm 17mm}} body {{font:10.5pt 'Segoe UI',sans-serif;color:#26373b;line-height:1.4}}
    h1,h2 {{color:#164651;line-height:1.15;break-after:avoid}} h1 {{font-size:25pt}}
    table {{width:100%;border-collapse:collapse;margin:8pt 0}} thead {{display:table-header-group}}
    td,th {{padding:5pt;border-bottom:1px solid #c6dade;vertical-align:top;text-align:left}} th {{background:#e8f3f4}}
    tr {{break-inside:avoid}} .signal {{color:#863e35}} .newpage {{break-before:page}}
    .newpage + table :is(td,th):first-child {{white-space:nowrap}}</style><body>
    <h1>{TITLE}</h1><p class=signal>Fictional engineering evaluation. Independent clinician review pending.</p>
    <p>The existing application replayed the published V0.5.1 patient messages in 75 fictional consultations, including the same
    attachments and authorized memory profile. The candidate used local inference and the existing P0 protection. No reserved cases were used.</p>
    <h2>Comparative outcomes</h2>{table(("Measure", "Published V0.5.1", "P1 replay"), totals)}
    <p>The shared question and differential screens are language-pattern measures. The question screen is separate from published scoring.
    Citation integrity checks fields and digests. Two-word overlap is a relevance screen, and a clinician must check whether the excerpt supports the reasoning.</p>
    <h2>Observed runtime paths</h2>
    <p>The separate V0.5.1 ASGI replay recorded {old_asgi['provider_attempts']} Ollama attempts and an opening p95 of
    {old_asgi['first_turn_latency']['p95_ms'] / 1000:.2f} seconds. This comparison still reflects different prompts and task budgets.</p>
    <p>Ollama attempts {after['local_adapter_attempts']}; adapter completions {after['local_adapter_completions']}.
    Gateway outcomes {escape(observed)}. Clinical state persisted on {fraction(after['state_persisted_on_semantic_turn'])}
    semantic turns. At least one earlier observation survived in {fraction(after['prior_observation_retained_in_same_episode'])}
    eligible same-episode transitions. These counts exclude a verified change of subject or episode.</p>
    <p>P0 potassium guidance and original fields retained: {after['frozen_potassium']['prompt_review_on_all_turns']} and
    {after['frozen_potassium']['exact_on_upload']}. Provider attempts: {after['frozen_potassium']['provider_attempts']}.</p>
    <h2>Remaining gaps</h2>
    <p>CLINICAL-040 displayed the authorized chart facts and then redirected the generic follow-up. CLINICAL-061 received
    two substantially equivalent questions. The shared follow-up screen measured 33.9% across all turns. The proposed
    85% follow-up gate requires independently adjudicated dimensions.</p>
    <h2>Separate development probes</h2>{dev}
    <p>The live probes produced focused questions in Hindi and Tamil and conservative clarification during a provider outage.
    The continuity probe missed the initial short duration answer and captured the later explicit correction and negative.
    The unrelated control produced an evidence abstention without addressing the question. It should have received a scope redirect.</p>
    <p>Fixed historical patient turns may not answer a question newly asked by P1. This limits comparisons of multi-turn reasoning.
    The previous timings include browser transport. P1 timings are ASGI reply times on one workstation with loopback inference.
    Review the transcripts, incomplete follow-ups, policy errors and language limitations before considering a clinical study.</p>
    <h2 class=newpage>Frozen case index</h2>{index}</body></html>"""


def main():
    results = read(HOME / "P1_RESULTS.json")
    transcript = read(HOME / "P1_TRANSCRIPTS.json")
    report = summary(results, transcript)
    (HOME / "p1-report.html").write_text(report, encoding="utf-8", newline="\n")
    with edge_session(HOME) as edge:
        target = edge.call("Target.createTarget", _target=False, url="about:blank")["targetId"]
        edge.session = edge.call("Target.attachToTarget", _target=False, targetId=target, flatten=True)["sessionId"]
        frame = edge.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
        edge.call("Page.setDocumentContent", frameId=frame, html=report)
        assert edge.evaluate("document.fonts.ready.then(() => document.querySelectorAll('tr').length)") >= 75
        printed = edge.call("Page.printToPDF", printBackground=True, preferCSSPageSize=True)
    raw = PdfReader(BytesIO(base64.b64decode(printed["data"])), strict=True)
    output = PdfWriter()
    output.append_pages_from_reader(raw)
    output.metadata = None
    output.add_metadata({"/Title": TITLE})
    path = HOME / "P1_REPORT.pdf"
    output.write(path)
    final = PdfReader(path, strict=True)
    assert [page.extract_text() for page in final.pages] == [page.extract_text() for page in raw.pages]
    print(f"Rendered {len(final.pages)} PDF pages from the audited results.")


if __name__ == "__main__":
    main()
