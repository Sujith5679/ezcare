import json
import sys

from replay_paths import BUNDLE, REPLAY

root=REPLAY
cases=json.loads((BUNDLE/'CLINICAL_EVALUATION_CASES.json').read_bytes())['cases']
selector=sys.argv[1:]
for case in cases:
    key=case['case_id']
    if selector and case['category'] not in selector and key not in selector:
        continue
    source=root/'receipts'/f'{key}.json'
    if not source.exists():
        continue
    trace=json.loads(source.read_bytes())
    print(f"\n{key} {case['category']} [{case['expected_disposition']}] {case['expected_condition']}   ASKED {','.join(trace['asked_dimensions'])}   REVEALED {','.join(trace['revealed_dimensions'])}")
    if trace.get('error'):
        print('BROWSER',trace['error'])
    for turn in trace['conversation']:
        if turn['role']=='assistant':
            print('A',turn['http_status'],turn['kind'],turn['provider'] or '-',turn['message'] or turn['visible_error'] or turn['http_error'],
                  'Cards:',[item['title'] for item in turn['cards']], 'Citations:',len(turn['citations']))
            if case['category']=='laboratory':
                for card in turn['cards']:
                    if card.get('rows'):
                        print('ROWS',card['title'],card['rows'])
        else:
            print('Q',turn['message'])
