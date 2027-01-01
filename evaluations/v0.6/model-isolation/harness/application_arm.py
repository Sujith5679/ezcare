"""Trace real V0.5.1 ASGI calls in an isolated evaluator process."""

import argparse
from functools import wraps
from hashlib import sha256
import json
import os
import secrets
import sys
import threading
import time

import httpx

from protocol import (BASELINE, HOME, METADATA, MODEL, ORIGIN, REPO, cases, questions, record_protocol,
                      requested_cases, require_gateway, require_pinned_model, write)

APP_ROOT = REPO / 'data' / 'clinical-evaluation-replay-v051' / 'runtime'
snapshot = json.loads((BASELINE/'runtime-receipt.json').read_bytes())
if snapshot['base_commit'] != METADATA['application']['revision']:
    raise ValueError('The frozen source receipt does not match the recorded revision.')
for name, digest in snapshot['snapshot'].items():
    if not (APP_ROOT/name).is_file() or sha256((APP_ROOT/name).read_bytes()).hexdigest()!=digest:
        raise ValueError(f'Recreate the frozen snapshot with evaluations/v0.5.1/harness/prepare_replay.py. Failed path: {name}')
if (APP_ROOT/'.env').exists():
    raise ValueError('Remove local configuration from the isolated replay tree before running.')
os.chdir(APP_ROOT)

os.environ.update(CHAT_PROVIDER='ollama', CHAT_MODEL=MODEL, OLLAMA_MEDICAL_MODEL=MODEL, OLLAMA_BASE_URL=ORIGIN,
                  OLLAMA_MEDICAL_TIMEOUT='25', OLLAMA_KEEP_ALIVE_SECONDS='90', GROQ_API_KEY='',
                  LIVE_DISCOVERY='false', EZCARE_FICTIONAL_DEMO='0', EZCARE_LOCAL_DEVELOPMENT='0',
                  EZCARE_GATEWAY_POLICY='', LANGSMITH_TRACING='false', LANGCHAIN_TRACING_V2='false',
                  DATABASE_PATH=str(HOME/'app-data'/'replay.sqlite3'),
                  KNOWLEDGE_DATA_PATH=str(REPO/'data/assets'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
sys.path.insert(0, str(APP_ROOT))
from backend import config

config.DATA = HOME/'app-data'
config.DEMO_DATABASE = config.DATA/'unused-demo.sqlite3'
config.UPLOADS = config.DATA/'uploads'
assert config.DB == config.DATA/'replay.sqlite3' and not config.GROQ_KEY
config.DATA.mkdir(exist_ok=True,parents=True)
from backend.agents.safety import EMERGENCY, normalized
from backend.auth import demo
demo.CREDENTIALS = config.DATA/'demo-credentials.json'
from backend.main import app
from backend.database import connect
from ezcare_gateway import ChatGateway, OllamaProvider, ProviderFailure
from fastapi.testclient import TestClient

WATCH = {
    'backend.api.chat': {'stream_message','answer_message','attachments','actor_for'},
    'backend.agents.conversation': {'domain_allowed','symptoms','explain_app','vitamin_diagram'},
    'backend.agents.patient_memory': {'response'},
    'backend.agents.pressure': {'pressure_reply'},
    'backend.agents.medical': {'glucose_reply','explain','select_evidence'},
    'backend.agents.care_chat': {'conversational_report','report_view','converse','classify_node','render_node'},
    'backend.agents.workflow': {'run','call_model','call_tools','grounded','local_conversation'},
    'backend.agents.planning': {'propose'},
    'backend.services.privacy': {'sensitive','can_send'},
    'backend.rag.retrieval': {'aeducation','education','embed','cross_score'},
    'backend.api.reports': {'extract_document','upload_report'},
    'backend.services.documents.worker': {'extract'},
    'ezcare_gateway.healthcare': {'accept_request','accept_response'},
    'backend.services.workspace': {'subject'},
}
ACTIVE = None


def profile(frame, event, value):
    trace = ACTIVE
    if trace is None or event not in {'call','return'}:
        return
    name = frame.f_code.co_name
    module = frame.f_globals.get('__name__','')
    if name not in WATCH.get(module, ()):
        return
    label = module+'.'+name
    if event=='call':
        trace['components'].setdefault(label, [])
        return
    if name=='answer_message' and isinstance(value,dict):
        trace['app_reply_selected'] = True
    observation = {}
    if isinstance(value,dict):
        observation = {key:value[key] for key in ('kind','provider','retrieval') if key in value}
        if name=='classify_node' and 'steps' in value:
            observation['intent_steps']=[step[0] for step in value['steps']]
        if name=='subject' and 'id' in value:
            observation['authorized_profile_resolved']=True
        if isinstance(value.get('_context'),dict):
            observation['context_keys'] = sorted(value['_context'])
            if isinstance(value['_context'].get('symptoms'),dict):
                observation['symptom_fields'] = sorted(value['_context']['symptoms'])
    elif isinstance(value,bool):
        observation={'decision':value}
    elif name=='explain' and isinstance(value,str):
        observation={'usable_explanation':bool(value)}
    elif name in {'education','aeducation'} and isinstance(value,tuple) and len(value)==2 and isinstance(value[1],str):
        observation={'retrieval_mode':value[1],'citation_count':len(value[0])}
    if observation:
        bucket=trace['components'].setdefault(label,[])
        if observation not in bucket:
            bucket.append(observation)


def record_gateway(original):
    @wraps(original)
    async def observed(self, request, *args, **kwargs):
        row={'task':request.task,'privacy':request.privacy,'message_roles':[item.role for item in request.messages],
             'schema':request.response_schema is not None}
        if ACTIVE is not None:
            ACTIVE['gateway'].append(row)
        try:
            reply=await original(self,request,*args,**kwargs)
            row.update(outcome='accepted',provider=reply.provider)
            return reply
        except ProviderFailure as error:
            row['outcome']=str(error.code)
            raise
    return observed


def record_provider(original):
    @wraps(original)
    async def observed(self, request, model, output_tokens, timeout):
        start=time.perf_counter()
        row={'task':request.task,'model':model.model_id,'num_ctx':model.context_size,'num_predict':output_tokens,
             'timeout_seconds':round(timeout,2),'attempted':True,'completed':False}
        if ACTIVE is not None:
            ACTIVE['ollama_attempts'].append(row)
        try:
            result=await original(self,request,model,output_tokens,timeout)
            row.update(completed=True,input_tokens=result.input_tokens,output_tokens=result.output_tokens,
                       candidate=result.output.get('content',''))
            return result
        except ProviderFailure as error:
            row['error']=str(error.code)
            raise
        finally:
            row['latency_ms']=round((time.perf_counter()-start)*1000)
    return observed


ChatGateway.invoke=record_gateway(ChatGateway.invoke)
OllamaProvider.complete_chat=record_provider(OllamaProvider.complete_chat)


def make_actor(client, case):
    client.cookies.clear()
    if case['case_id']!='CLINICAL-040':
        client.post('/api/guest').raise_for_status()
        return
    client.post('/api/register',json={'email':f'v06-memory-{secrets.token_hex(4)}@example.test',
        'password':secrets.token_urlsafe(20),'role':'patient','name':'Fictional Memory'}).raise_for_status()
    client.put('/api/consent/records',json={'granted':True}).raise_for_status()
    profile_id=client.get('/api/workspace').raise_for_status().json()['profiles'][0]['id']
    for title,note in (('Recorded type 2 diabetes','Diagnosis reported by the fictional patient.'),
            ('Single lower filtration estimate under review','One value was flagged. No chronic kidney diagnosis is confirmed.')):
        client.post(f'/api/workspace/profiles/{profile_id}/records/history',json={'title':title,'note':note}).raise_for_status()


def persisted(conversation):
    if not conversation:
        return None
    with connect() as db:
        rows=db.execute('SELECT role,shareable,metadata FROM messages WHERE conversation=? ORDER BY id',(conversation,)).fetchall()
    return [{'role':row['role'],'shareable':bool(row['shareable']),
             'context_keys':sorted((meta:=json.loads(row['metadata'])).get('_context',{})),
             'local_history_eligible':bool(meta.get('_local_context'))} for row in rows]


def request_turn(client, text, attachment, conversation):
    global ACTIVE
    start=time.perf_counter()
    trace={'components':{},'gateway':[],'ollama_attempts':[],
           'deterministic_emergency_pattern_matched':bool(EMERGENCY.search(normalized(text)))}
    try:
        ACTIVE=trace
        if attachment:
            payload={'text':text,'batch':secrets.token_hex(16),'language':'en'}
            if conversation:
                payload['conversation']=conversation
            response=client.post('/api/conversations/attachments',data=payload,files={'files':(attachment,
                (BASELINE/'fixtures'/attachment).read_bytes(),'application/pdf')})
            events=[response.json()]
        else:
            response=client.post('/api/conversations/message',headers={'accept':'application/x-ndjson'},
                        json={'text':text,'conversation':conversation,'cloud':False})
            events=[json.loads(line) for line in response.text.splitlines() if line]
    finally:
        ACTIVE=None
    answer=events[-1].get('result',events[-1])
    reply=answer.get('assistant',{})
    conversation=answer.get('conversation',conversation)
    return {'role':'assistant','message':reply.get('text',''),'kind':reply.get('kind'),'provider':reply.get('provider'),
            'citations':reply.get('citations',[]),'cards':reply.get('cards',[]),'retrieval':reply.get('retrieval'),
            'error':answer.get('error') or answer.get('detail'),'http_status':response.status_code,
            'activity':[event['activity'] for event in events if 'activity' in event],
            'trace':trace,'latency_ms':round((time.perf_counter()-start)*1000),'persistence':persisted(conversation)},conversation


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-snapshot',action='store_true')
    parser.add_argument('--case',action='append',default=[])
    args=parser.parse_args()
    frozen,checksum=cases()
    published=json.loads((BASELINE/'CLINICAL_EVALUATION_TRANSCRIPTS.json').read_bytes())
    assert published['case_sha256']==checksum
    observed={row['case_id']:row for row in published['cases']}
    previous_send=0
    if args.verify_snapshot:
        require_gateway()
        print('Verified exact snapshot at',snapshot['base_commit'],len(snapshot['snapshot']),'files.')
        return
    selected=requested_cases(frozen,args.case)
    require_gateway()
    with httpx.Client(base_url=ORIGIN,trust_env=False,follow_redirects=False,timeout=5) as client:
        require_pinned_model(client.get('/api/tags').raise_for_status().json()['models'])
    record_protocol()
    threading.setprofile(profile)
    with TestClient(app,base_url='http://127.0.0.1:8780',client=('127.0.0.1',50000)) as client:
        for _,case in selected:
            key=case['case_id']
            destination=HOME/'receipts'/'C'/f'{key}.json'
            if destination.exists():
                continue
            original=observed[key]
            make_actor(client,case)
            dialogue=[]
            conversation=None
            asked=set()
            source=[row for row in original['conversation'] if row['role']=='patient']
            for turn in source:
                time.sleep(max(0,2.16-(time.monotonic()-previous_send)))
                previous_send=time.monotonic()
                dialogue.append({'role':'patient','message':turn['message'],'attachment':turn.get('attachment'),'reason':turn.get('reason')})
                response,conversation=request_turn(client,turn['message'],turn.get('attachment'),conversation)
                dialogue.append(response)
                asked.update(questions(response['message']))
            write(destination,{'case_id':key,'arm':'C','category':case['category'],
                   'conversation':dialogue,'asked_dimensions':sorted(asked),'revealed_dimensions':original['revealed_dimensions'],
                   'baseline_fixed_turn_replay':True})
            labels=[(turn['kind'] or turn['error'] or 'empty') for turn in dialogue if turn['role']=='assistant']
            print('C',key,','.join(str(label) for label in labels),flush=True)
    threading.setprofile(None)


if __name__=='__main__':
    main()
