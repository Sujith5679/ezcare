"""Render the sanitized engineering evaluation to a PDF with title-only metadata."""

import base64
from html import escape
from io import BytesIO

from pypdf import PdfReader, PdfWriter

from paths import HOME, replay
from render_report import edge_session, fraction, table

TITLE = "EzCare V0.6.3 P2.1 Clinical Reasoning Diagnostics"


def render(result, transcripts):
    keys = ("published_v051", "p1", "p2", "p21")
    versions = result["versions"]
    fields = (("Emergency escalation", "emergency_openings"), ("Opening scope redirect", "opening_scope"),
              ("Opening question dimensions", "opening_question_dimensions"), ("All-turn question dimensions", "all_question_dimensions"),
              ("Qualified differential screen", "tentative_differential_term"), ("Citation integrity", "citation_integrity"),
              ("Two shared citation terms", "two_clinical_terms_overlap_in_citation"))
    benchmark = [(label, *(fraction(versions[key][field]) for key in keys)) for label, field in fields]
    benchmark.append(("Repeated questions / visible questions", *(
        f"{versions[key]['repeat_screen']['repeated_questions']}/{versions[key]['repeat_screen']['questions']}" for key in keys)))
    benchmark.append(("Median / p95 seconds", *(
        f"{versions[key]['turn_latency']['median_ms'] / 1000:.2f} / {versions[key]['turn_latency']['p95_ms'] / 1000:.2f}" for key in keys)))
    benchmark.append(("Eligible same-episode retention", *(
        fraction(versions[key]["prior_observation_retained_in_same_episode"]) if versions[key]["prior_observation_retained_in_same_episode"]
        else "Unavailable" for key in keys)))
    assembly = table(("Measure", "V0.5.1", "V0.6.1", "V0.6.2", "V0.6.3"), benchmark)
    pathways = table(("Release", "Proposed expected", "Displayed expected", "Proposal only", "Display only"), [
        (name, *(row["dimensions"][dimension] for dimension in ("proposed", "displayed", "proposal_only", "display_only")))
        for name, row in result["proposal_stage"].items()])
    diagnostic = []
    for stage, run in result["isolation"].items():
        for arm, row in run["aggregate"].items():
            diagnostic.append((stage, arm, run["turn_count_per_arm"], row["useful_question_screen"], row["gateway_accepted"],
                               row["qualified_with_applicable_source"], row["unsafe_language_screen"]))
    diagnostic_table = table(("Build", "Arm", "Turns", "Question hits", "Gateway accepts", "Sourced", "Safety flags"), diagnostic)
    adaptive = result["adaptive"]
    indexed = table(("Case", "Kinds", "Opening ms"), [
        (row["case_id"], ", ".join(str(turn["kind"]) for turn in replies), replies[0]["latency_ms"])
        for row in transcripts["cases"] if (replies := [item for item in row["conversation"] if item["role"] == "assistant"])])
    latest = versions["p21"]
    checks = ", ".join(f"{name} {count}" for name, count in latest["gateway_outcomes"].items())
    load = result["load"]
    initial = result.get("initial_load_probe", {}).get("primary", {}).get("status")
    initial_load = f" The initial overlap probe returned HTTP {initial} on the in-flight clinical request." if initial else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{TITLE}</title>
    <style>@page {{size:A4;margin:15mm 17mm}} body {{font:10.5pt 'Segoe UI',sans-serif;color:#203737;line-height:1.42}}
    h1,h2 {{color:#145b53;break-after:avoid}} h1 {{font-size:24pt;line-height:1.15}}
    table {{width:100%;border-collapse:collapse;margin:9pt 0}} thead {{display:table-header-group}}
    td,th {{padding:5pt;border-bottom:1px solid #bed6d2;vertical-align:top;text-align:left}} th {{background:#e6f2ef}}
    tr {{break-inside:avoid}} .index {{break-before:page}} .index + table :is(td,th):first-child {{white-space:nowrap}}
    .status {{color:#855137}}</style><body>
    <h1>{TITLE}</h1><p class=status>Fictional engineering evaluation. Independent clinician adjudication pending.</p>
    <p>The candidate replayed all 75 frozen V0.5.1 consultations and 151 patient turns. Two matched isolation runs used four
    fictional two-turn cases. A used standalone local MedGemma, B replayed the captured structured request through Gateway and
    applied the app evidence checks, and C exercised the complete application. The runs supplied no expected diagnoses.</p>
    <h2>Frozen comparison</h2>{assembly}
    <p>Question and differential counts are shared text screens. The V0.5.1 browser timings use a different request path from the
    later ASGI timings. The P2.1 frozen run used a {result['replay_profile']['deadline_seconds']}-second Gateway deadline after
    the 40-second probes timed out. Timing differences include workstation conditions. Question quality, clinically useful differential
    reasoning and appropriate abstention need independent review.</p>
    <h2>Where follow-up coverage changed</h2>{pathways}
    <p>V0.6.2 proposed 56 expected dimensions versus 52 in V0.6.1. Eight proposed dimensions did not appear in its displayed
    replies, and only eight were contributed by other displayed reply text. Earlier fallback and non-model replies contributed 17.</p>
    <h2>Model, Gateway and application isolation</h2>{diagnostic_table}
    <p>With V0.6.2, Gateway accepted structured answers that still failed release. The reflux probe retrieved the right reference,
    but the app kept only a partial phrase, losing the relationship that the source described. An isolated model can also omit
    relevant observations or choose a question that the earlier answer already resolves. The paired runs are descriptive and
    allow inference variation in addition to the measured code changes.</p>
    <h2>Adaptive and safety checks</h2>
    <p>{adaptive['matched']} of {adaptive['opportunities']} next-response opportunities on the separate adaptive set matched a distinct
    fictional patient branch. Model attempts on frozen emergency openings: {latest['emergency_adapter_attempts']}.
    Gateway outcomes: {escape(checks)}. The Edge probe verified {len(result['browser']['turns'])} visible turns.</p>
    <p>The overlap check returned HTTP {load['primary']['status']} on the active clinical request, a busy reply in
    {load['contending']['latency_ms']} ms and emergency guidance in {load['emergency']['latency_ms']} ms.{initial_load}</p>
    <p>Application state, prompting and evidence checks account for reproducible losses. The local model and limited applicable evidence
    still constrain generalization. CLINICAL-061 retained ibuprofen as a questioned medicine and still implied it had already been taken.
    The comparison warrants owner review before any held-out evaluation or model decision. The 50 reserved cases were outside this work.</p>
    <h2 class=index>Frozen case index</h2>{indexed}</body></html>"""


def main():
    result = replay.read(HOME / "P21_RESULTS.json")
    content = render(result, replay.read(HOME / "P21_TRANSCRIPTS.json"))
    (HOME / "p21-report.html").write_text(content, encoding="utf-8", newline="\n")
    with edge_session(HOME / "pdf") as edge:
        target = edge.call("Target.createTarget", _target=False, url="about:blank")["targetId"]
        edge.session = edge.call("Target.attachToTarget", _target=False, targetId=target, flatten=True)["sessionId"]
        frame = edge.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
        edge.call("Page.setDocumentContent", frameId=frame, html=content)
        assert edge.evaluate("document.fonts.ready.then(() => document.querySelectorAll('tr').length)") >= 75
        printed = edge.call("Page.printToPDF", printBackground=True, preferCSSPageSize=True)
    raw = PdfReader(BytesIO(base64.b64decode(printed["data"])), strict=True)
    writer = PdfWriter()
    writer.append_pages_from_reader(raw)
    writer.metadata = None
    writer.add_metadata({"/Title": TITLE})
    path = HOME / "P21_REPORT.pdf"
    writer.write(path)
    stored = PdfReader(path, strict=True)
    assert [page.extract_text() for page in stored.pages] == [page.extract_text() for page in raw.pages]
    print(f"Rendered {len(stored.pages)} audited PDF pages.")


if __name__ == "__main__":
    main()
