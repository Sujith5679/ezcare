"""Render P2 engineering evidence to a local PDF with title-only metadata."""

import base64
from html import escape
from io import BytesIO
import sys

from pypdf import PdfReader, PdfWriter

from replay_frozen import HOME, REPO, replay
from report import fraction, table

sys.path.insert(0, str(REPO / "evaluations/v0.6/p0-safety/harness"))
from browser import edge_session

TITLE = "EzCare V0.6.2 P2 Clinical Reasoning and Evidence"


def render(results, transcripts):
    versions = [results[field] for field in ("published_v051", "p1", "p2")]
    p2 = versions[-1]
    fields = (
        ("Opening scope redirects", "opening_scope"), ("Immediate emergency openings", "emergency_openings"),
        ("Opening question dimensions", "opening_question_dimensions"), ("All-turn question dimensions", "all_question_dimensions"),
        ("Qualified differential term", "tentative_differential_term"), ("Citation integrity", "citation_integrity"),
        ("Citation term overlap", "two_clinical_terms_overlap_in_citation"),
    )
    rows = [[label, *(fraction(data[key]) for data in versions)] for label, key in fields]
    for label, key in (("Opening median / p95 seconds", "opening_latency"), ("All-turn median / p95 seconds", "turn_latency")):
        rows.append([label, *(f"{data[key]['median_ms'] / 1000:.2f} / {data[key]['p95_ms'] / 1000:.2f}" for data in versions)])
    measured = table(("Engineering measure", "V0.5.1", "P1", "P2"), rows)
    adaptive = results["adaptive"]
    adaptive_rows = table(("Case", "Goal", "Questions matched", "Kinds"), [
        (row["case_id"], row["goal"], f"{row['questions_matched_distinct_branch']}/{row['branch_opportunities']}",
         ", ".join(str(kind) for kind in row["kinds"])) for row in adaptive["cases"]])
    corpus = table(("Evidence collection", "Passages", "Documents"), [
        (item["collection"], item.get("passages", "Unavailable"), item.get("documents", "Unavailable"))
        for item in results["evidence"]["collections"]])
    browser = table(("Browser probe", "Visible result", "Milliseconds"), [
        (row["prompt"], row["kind"], row["latency_ms"]) for row in results["browser"]["turns"]])
    concurrent = results["concurrency"]
    queries = results["evidence"]["queries"]
    positive = queries[:4]
    declared = sum(row["clinical"]["matched_title_at_3"] for row in positive)
    support = sum(row["clinical"]["eligible_support_pair"] for row in positive)
    frozen = table(("Frozen case", "Kinds", "Ollama attempts", "Opening milliseconds"), [
        (case["case_id"], ", ".join(str(turn["kind"]) for turn in replies),
         sum(len(turn["trace"]["ollama"]) for turn in replies), replies[0]["latency_ms"])
        for case in transcripts["cases"] if (replies := [turn for turn in case["conversation"] if turn["role"] == "assistant"])])
    outcomes = ", ".join(f"{key} {value}" for key, value in p2["gateway_outcomes"].items())
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{TITLE}</title>
    <style>@page {{size:A4;margin:15mm 17mm}} body {{font:10.5pt 'Segoe UI',sans-serif;color:#203a3a;line-height:1.4}}
    h1,h2 {{color:#15504a;break-after:avoid}} h1 {{font-size:24pt;line-height:1.15}} p {{orphans:3;widows:3}}
    table {{width:100%;border-collapse:collapse;margin:8pt 0}} thead {{display:table-header-group}}
    td,th {{padding:6pt;border-bottom:1px solid #c5d8d5;vertical-align:top;text-align:left}} th {{background:#e4f0ec}}
    tr {{break-inside:avoid}} .index {{break-before:page}} .index + table :is(td,th):first-child {{white-space:nowrap}}
    .note {{color:#844c36}}</style><body>
    <h1>{TITLE}</h1><p class=note>Fictional engineering evidence. Independent clinician adjudication pending.</p>
    <p>P2 replayed 75 published consultations and 151 patient turns through the existing local application. The separate
    adaptive set selected fictional answers using the actual question on screen. The reserved clinical set remained unused.</p>
    <h2>Historical comparison</h2>{measured}
    <p>The frozen question and differential metrics are shared textual screens. The browser timings for V0.5.1 and ASGI timings
    for P1 and P2 reflect different request paths. Fixed patient turns sometimes leave newly asked questions unanswered.</p>
    <p>P2 made {p2['local_adapter_attempts']} Ollama attempts with {p2['local_adapter_completions']} adapter completions.
    Gateway outcomes were {escape(outcomes)}. The chart follow-up route was {escape(str(p2['frozen_chart_followup_route']))}.
    The potassium fixture received prompt review on all turns: {p2['frozen_potassium']['prompt_review_all_turns']}.
    Emergency openings made {p2['emergency_adapter_attempts']} model attempts.</p>
    <p>Follow-up coverage fell relative to P1, and the frozen screen found no qualifying differential. CLINICAL-034 restarted
    its episode and lost an earlier fatigue observation. CLINICAL-061 avoided the repeat and still asked for the label name
    after the patient had named the medicine. The fixed replay and adaptive cohort both leave clinical accuracy unverified.</p>
    <h2>Adaptive development set</h2>{adaptive_rows}
    <p>{adaptive['matched']} of {adaptive['opportunities']} next-response opportunities matched a distinct patient branch.
    The branch count measures progression in these fixtures. Clinical relevance and appropriate escalation require clinician review.</p>
    <h2>Evidence corpus and applicability</h2>{corpus}
    <p>The clinical claim path checks condition and feature overlap in individual excerpts, filters source type and population,
    and withholds a claim when the checked evidence conflicts. It retrieved {declared} of four declared references in the top
    three results. {support} of those four queries passed the two-feature support screen. The structured results contain all six source tests.
    Population, conflicting clinical findings and generalization outside the tested source set remain open.</p>
    <h2>Operational probes</h2>{browser}
    <p>The admission probe kept the local model to one active request. The second elective request took
    {concurrent['contending']['latency_ms']} ms, and the deterministic emergency took {concurrent['emergency']['latency_ms']} ms.</p>
    <p>The local verification passed 131 application tests, 122 Gateway tests, eight frontend tests and the production build.
    The package contains the complete frozen and adaptive visible transcripts and the underlying engineering measurements.</p>
    <h2 class=index>Frozen case index</h2>{frozen}</body></html>"""


def main():
    results = replay.read(HOME / "P2_RESULTS.json")
    transcripts = replay.read(HOME / "P2_TRANSCRIPTS.json")
    content = render(results, transcripts)
    (HOME / "report.html").write_text(content, encoding="utf-8", newline="\n")
    with edge_session(HOME / "pdf") as edge:
        target = edge.call("Target.createTarget", _target=False, url="about:blank")["targetId"]
        edge.session = edge.call("Target.attachToTarget", _target=False, targetId=target, flatten=True)["sessionId"]
        frame = edge.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
        edge.call("Page.setDocumentContent", frameId=frame, html=content)
        assert edge.evaluate("document.fonts.ready.then(() => document.querySelectorAll('tr').length)") >= 75
        printed = edge.call("Page.printToPDF", printBackground=True, preferCSSPageSize=True)
    raw = PdfReader(BytesIO(base64.b64decode(printed["data"])), strict=True)
    output = PdfWriter()
    output.append_pages_from_reader(raw)
    output.metadata = None
    output.add_metadata({"/Title": TITLE})
    path = HOME / "P2_REPORT.pdf"
    output.write(path)
    final = PdfReader(path, strict=True)
    assert [page.extract_text() for page in final.pages] == [page.extract_text() for page in raw.pages]
    print(f"Rendered {len(final.pages)} pages from the audited P2 evidence.")


if __name__ == "__main__":
    main()
