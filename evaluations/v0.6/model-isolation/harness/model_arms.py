"""Compare native loopback MedGemma to the existing Gateway using identical inputs."""

import argparse
import asyncio
from contextvars import ContextVar
import json
from time import perf_counter

import httpx
from ezcare_gateway import ChatGateway, ChatLimits, ChatModel, ChatRequest, OllamaProvider, ProviderFailure, TaskRoute
from ezcare_gateway.healthcare import accept_request, accept_response

from protocol import (CONTEXT, DEADLINE, HOME, MAX_OUTPUT, MAX_TURNS, MODEL, ORIGIN, SYSTEM, cases, follow_up,
                      model_input, questions, record_protocol, requested_cases, require_gateway, require_pinned_model, write)

TRACE = ContextVar('current_trial')


class ObservedProvider(OllamaProvider):
    async def complete_chat(self, request, model, output_tokens, timeout):
        trace = TRACE.get()
        trace['provider_attempted'] = True
        result = await super().complete_chat(request, model, output_tokens, timeout)
        trace['provider_completed'] = True
        trace['candidate'] = result.output.get('content', '')
        trace['usage'] = {'input_tokens':result.input_tokens,'output_tokens':result.output_tokens}
        return result


async def raw_reply(client, messages):
    trace = {'provider_attempted':True, 'provider_completed':False}
    text = []
    start = perf_counter()
    payload = {'model':MODEL,'messages':messages,'stream':True,'think':False,'keep_alive':180,
               'options':{'num_ctx':CONTEXT,'num_predict':MAX_OUTPUT,'num_gpu':0}}
    try:
        async with asyncio.timeout(DEADLINE):
            async with client.stream('POST','/api/chat',json=payload) as result:
                result.raise_for_status()
                async for line in result.aiter_lines():
                    if not line:
                        continue
                    event = json.loads(line)
                    if event.get('error'):
                        raise ValueError('provider_error')
                    text.append(event.get('message',{}).get('content',''))
                    if event.get('done'):
                        trace.update(provider_completed=True, done_reason=event.get('done_reason'),
                                     usage={'input_tokens':event.get('prompt_eval_count'),'output_tokens':event.get('eval_count')})
                        break
        if not trace['provider_completed']:
            trace['error'] = 'incomplete_stream'
    except (TimeoutError,httpx.TimeoutException):
        trace['error'] = 'provider_timeout'
    except (httpx.HTTPError,ValueError):
        trace['error'] = 'provider_error'
    trace['candidate']=''.join(text)
    trace['message'] = trace['candidate'] if trace['provider_completed'] else ''
    trace['latency_ms'] = round((perf_counter()-start)*1000)
    return trace


async def guarded_reply(gateway, case_id, messages):
    trace = {'provider_attempted':False,'provider_completed':False,'message':'','activity':[]}
    token=TRACE.set(trace)
    start=perf_counter()
    try:
        request=ChatRequest(task='medical',actor=case_id,privacy='private',messages=messages,max_output_tokens=MAX_OUTPUT)
        reply=await gateway.invoke(request,trace['activity'].append)
        trace['message']=reply.message.content
    except ProviderFailure as exc:
        trace['error']=str(exc.code)
    finally:
        TRACE.reset(token)
    trace['latency_ms']=round((perf_counter()-start)*1000)
    return trace


async def run_case(case, arm, invoke):
    path=HOME/'receipts'/arm/(case['case_id']+'.json')
    if path.exists():
        return
    initial=model_input(case)
    messages=[{'role':'system','content':SYSTEM}]
    dialogue=[]
    asked=set()
    revealed=[]
    text=initial
    for turn in range(MAX_TURNS):
        messages.append({'role':'user','content':text})
        dialogue.append({'role':'patient','message':text})
        answer=await invoke(messages)
        dialogue.append({'role':'assistant',**answer})
        message=answer['message']
        asked.update(questions(message))
        if turn + 1 == MAX_TURNS or not message:
            break
        text, new=follow_up(case,message,revealed)
        if not text:
            break
        revealed.extend(new)
        messages.append({'role':'assistant','content':message})
    write(path,{'case_id':case['case_id'],'arm':arm,'category':case['category'],'conversation':dialogue,
                'asked_dimensions':sorted(asked),'revealed_dimensions':revealed})
    done=[turn.get('error','ok') for turn in dialogue if turn['role']=='assistant']
    print(arm,case['case_id'],','.join(done),flush=True)


async def main(selected_cases):
    rows,_=cases()
    selected=requested_cases(rows,selected_cases)
    require_gateway()
    model=ChatModel(provider='ollama',model_id=MODEL,capabilities=['text'],max_input_tokens=4096,
                    max_output_tokens=MAX_OUTPUT,context_size=CONTEXT,cpu_only=True)
    gateway=ChatGateway({'local':model},{'medical':TaskRoute(models=['local'],timeout_seconds=DEADLINE,private_only=True)},
                        {'ollama':lambda:ObservedProvider(ORIGIN,keep_alive=180)},
                        limits=ChatLimits(provider_concurrency=1),request_hook=accept_request,response_hook=accept_response)
    async with httpx.AsyncClient(base_url=ORIGIN,trust_env=False,follow_redirects=False,timeout=DEADLINE) as client:
        tags=(await client.get('/api/tags')).raise_for_status().json()['models']
        require_pinned_model(tags)
        record_protocol()
        for index,case in selected:
            for arm in (('A','B') if index%2==0 else ('B','A')):
                if arm=='A':
                    await run_case(case,arm,lambda messages:raw_reply(client,messages))
                else:
                    await run_case(case,arm,lambda messages:guarded_reply(gateway,case['case_id'],messages))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',action='append',default=[],help='Optional frozen case ID for a smoke replay.')
    asyncio.run(main(parser.parse_args().case))
