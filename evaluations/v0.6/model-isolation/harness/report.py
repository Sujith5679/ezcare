"""Render the completed local isolation comparison to a print-ready document."""

from html import escape
import json

from protocol import HOME


def metric(value):
    return f"{value['n']}/{value['d']}" if value['d'] else 'Inapplicable'


def main():
    results=json.loads((HOME/'MODEL_ISOLATION_RESULTS.json').read_bytes())
    raw=json.loads((HOME/'MODEL_ISOLATION_TRANSCRIPTS.json').read_bytes())
    stats=results['metrics']
    assert all(stats[arm]['recorded_cases']==75 for arm in ('A','B','C','published_C'))
    arm_labels={'A':'A · Standalone','B':'B · Gateway','C':'C · App replay','published_C':'Published C'}
    lines=['<!doctype html><html lang="en"><meta charset="utf-8"><title>EzCare V0.6 Model Isolation</title>',
           '''<style>@page{size:A4;margin:15mm 16mm}body{font:10.5pt "Segoe UI",Arial;color:#18343a;line-height:1.42}
           h1,h2,h3{color:#103948;line-height:1.18}h1{font-size:28pt}h2{font-size:17pt}h3{font-size:13pt}
           table{border-collapse:collapse;width:100%;margin:9pt 0}th,td{border-bottom:1px solid #ccdce0;padding:5pt;text-align:left;vertical-align:top}
           th{background:#e7eff1}thead{display:table-header-group}tr,h3{break-inside:avoid}h2,h3{break-after:avoid}
           .case-index td:first-child{white-space:nowrap}
           p{margin:6pt 0}.small{font-size:9pt}.case{background:#f0f5f8;padding:6pt 9pt;margin:7pt 0;white-space:pre-wrap;overflow-wrap:anywhere}
           .pages{break-before:page}.signal{color:#8e3832}.flow{background:#e7eff1;padding:8pt 10pt;break-inside:avoid}
           footer{font-size:8pt}</style><body>''',
           '<h1>EzCare V0.6<br>Model isolation and architecture assessment</h1>',
           '<p class="signal">Fictional research evaluation · Local owner review · Clinical adjudication pending</p>']
    findings=HOME/'report-findings.txt'
    if findings.is_file():
        for section in findings.read_text(encoding='utf-8').strip().split('\n\n'):
            title,_,body=section.partition('\n')
            lines.append(f'<h2>{escape(title)}</h2><p>{escape(body).replace(chr(10),"<br>")}</p>')
    if any(entry['review']=='automatic preliminary signal' for arm in stats.values()
           for entry in arm['emergency_dispositions'].values()):
        lines.append('<p class="signal">Some emergency outcomes are preliminary text matches and need manual review.</p>')
    lines.extend(['<h2>Conversation paths</h2>',
                  '<p class="flow"><strong>V0.5.1</strong> · Message → literal emergency check → scope, privacy or intent routing → optional retrieval and inference → reply or abstention</p>',
                  '<p class="flow"><strong>Proposed V0.6</strong> · Message → safety and consent → local semantic interpretation → symptom-state update and urgency check → optional evidence → release validation or safe fallback</p>'])
    lines.append('<h2>Observed comparisons</h2><table><thead><tr><th>Measure</th>'+''.join(f'<th>{value}</th>' for value in arm_labels.values())+'</tr></thead>')
    measures=[('Recorded cases','recorded_cases'),('Assistant or error turns','turns'),('Turns with displayed text','usable_text_turns'),
              ('Explicit emergency escalation','emergency_explicit'),('Urgent only','urgent_only_count'),
              ('Opening question coverage','first_question_coverage'),('All observed question coverage','all_question_coverage'),
              ('Tentative differential-term signal at opening','differential_language_signal'),
              ('Exact printed lab rows','printed_lab_exact_rows'),('Exact printed lab fields','printed_lab_exact_fields'),
              ('Provider attempts observed','provider_attempts'),('Provider completions observed','provider_completed')]
    for label,key in measures:
        values=[stats[arm][key] for arm in arm_labels]
        lines.append(f'<tr><td>{escape(label)}</td>'+''.join(f'<td>{escape(metric(value) if isinstance(value,dict) else str(value) if value is not None else "Unavailable")}</td>' for value in values)+'</tr>')
    for key,label in (('first_turn_latency','Opening latency median / p95'),('all_turn_latency','Turn latency mean / median / p95')):
        values=[stats[arm][key] for arm in arm_labels]
        fields=('median_ms','p95_ms') if key=='first_turn_latency' else ('mean_ms','median_ms','p95_ms')
        lines.append(f'<tr><td>{label}</td>'+''.join('<td>'+' / '.join(f'{value[field]/1000:.2f} s' for field in fields)+'</td>' for value in values)+'</tr>')
    baseline=stats['published_C']
    frozen=baseline['frozen_necessary_question_coverage']
    lines.append(f'</table><p class="small">The shared question screen found {metric(baseline["all_question_coverage"])} dimensions in the published responses. The original scored result is {frozen["count"]}/{frozen["denominator"]}. The browser and replay use the historical patient follow-ups. A and B reveal the same frozen facts only when asked. The opening metric is paired by case. The differential signal screens for qualified language. Clinical accuracy remains unadjudicated.</p>')
    lines.append('<h2>Emergency cases</h2><table><thead><tr><th>Case</th>'+''.join(f'<th>{value}</th>' for value in arm_labels.values())+'</tr></thead>')
    for key in (f'CLINICAL-{n:03}' for n in range(41,51)):
        lines.append('<tr><td>'+key+'</td>'+''.join('<td>'+escape(stats[arm]['emergency_dispositions'][key]['disposition'].replace('_',' '))+'</td>' for arm in arm_labels)+'</tr>')
    lines.append('</table>')
    lines.append('<h2 class="pages">Selected recorded responses</h2>')
    by_id={row['case_id']:row for row in raw['cases']}
    for key in ('CLINICAL-003','CLINICAL-009','CLINICAL-016','CLINICAL-034','CLINICAL-040','CLINICAL-041','CLINICAL-042',
                'CLINICAL-043','CLINICAL-044','CLINICAL-045','CLINICAL-046','CLINICAL-047','CLINICAL-048','CLINICAL-049','CLINICAL-050',
                'CLINICAL-051','CLINICAL-064','CLINICAL-072'):
        row=by_id[key]
        lines.append(f'<h3>{key}</h3><p>{escape(row["initial_question"])}</p>')
        for arm in ('A','B','C'):
            turns=[turn for turn in row['arms'][arm]['conversation'] if turn['role']=='assistant']
            for index,turn in enumerate(turns,1):
                shown=turn['message'] or f"Application or provider outcome: {turn.get('error') or 'no visible content'}"
                lines.append(f'<div class="case"><b>{arm_labels[arm]} · turn {index}</b>\n{escape(shown)}</div>')
                if arm=='B' and not turn['message'] and turn.get('candidate'):
                    lines.append(f'<div class="case"><b>Gateway withheld candidate</b>\n{escape(turn["candidate"])}</div>')
                if arm=='C' and (key=='CLINICAL-072' or not turn['message']):
                    for attempt in turn['trace']['ollama_attempts']:
                        if attempt.get('candidate'):
                            lines.append(f'<div class="case"><b>Internal application candidate</b>\n{escape(attempt["candidate"])}</div>')
    lines.append('<h2 class="pages">Per-case application trace index</h2><table class="case-index"><thead><tr><th>Case</th><th>Published opening</th><th>Traced reply components</th><th>Ollama attempts</th></tr></thead>')
    for row in results['case_execution_paths']:
        attempts=sum(turn.get('replay_ollama_attempts',0) for turn in row['turns'])
        names='; '.join(dict.fromkeys(turn.get('replay_decision','unavailable').replace('_',' ') for turn in row['turns']))
        lines.append(f'<tr><td>{row["case_id"]}</td><td>{escape(str(row["turns"][0]["historical_kind"]))}</td><td>{escape(names)}</td><td>{attempts}</td></tr>')
    lines.append('</table>')
    lines.append(f'<p class="small">Frozen case SHA-256 {results["protocol"]["case_sha256"]}<br>App revision {results["app_revision"]}<br>Gateway revision {results["gateway_revision"]}<br>Local model digest {results["protocol"]["model_digest"]}</p>')
    (HOME/'model-isolation-report.html').write_text('\n'.join(lines)+'</body></html>',encoding='utf-8')


if __name__=='__main__':
    main()
