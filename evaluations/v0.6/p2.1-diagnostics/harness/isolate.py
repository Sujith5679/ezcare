"""Trace standalone, structured Gateway and complete application turns using identical patient inputs."""

import argparse
import asyncio
from contextvars import ContextVar
from functools import wraps
import json
from time import perf_counter

import httpx
from ezcare_gateway import ChatGateway, ChatRequest, OllamaProvider, ProviderFailure

from paths import BUNDLE, HOME, P2, replay
import adaptive

STAGE = ContextVar("reasoning_isolation", default=None)
NATIVE_SYSTEM = ("You are a healthcare research assistant. Use only the person's reported facts. Say what information is missing "
                 "and ask one useful follow-up question. Mention a possible explanation only with uncertainty when appropriate. "
                 "Avoid treatment, diagnosis and unsupported reassurance. Keep the response brief.")


def capture_runtime(clinical):
    original_gateway = ChatGateway.invoke
    original_search = clinical.aeducation

    @wraps(original_gateway)
    async def gateway(self, request, *args, **kwargs):
        trace = STAGE.get() if STAGE.get() is not None else replay.ACTIVE
        event = {"task": request.task, "privacy": request.privacy, "schema": request.response_schema is not None}
        if trace is not None:
            trace.setdefault("gateway", []).append(event)
            if request.task == clinical.TASK:
                trace["structured_messages"] = [{"role": m.role, "content": m.content} for m in request.messages]
        try:
            result = await original_gateway(self, request, *args, **kwargs)
            event.update(provider=result.provider, result="accepted")
            return result
        except ProviderFailure as error:
            event["result"] = str(error.code)
            raise

    @wraps(original_search)
    async def search(query, **kwargs):
        result, mode = await original_search(query, **kwargs)
        trace = STAGE.get() if STAGE.get() is not None else replay.ACTIVE
        if trace is not None:
            trace.setdefault("evidence_lookups", []).append({"query": query, "topic": kwargs.get("claim_topic"),
                "population": list(kwargs.get("population", ())), "mode": mode, "sources": result})
        return result, mode

    def wire(original):
        @wraps(original)
        async def complete(self, request, model, output_tokens, timeout):
            trace = STAGE.get()
            if trace is None:
                return await replay.observe_wire(original)(self, request, model, output_tokens, timeout)
            started = perf_counter()
            item = {"task": request.task, "context_tokens": model.context_size, "output_cap": output_tokens, "completed": False}
            trace.setdefault("ollama", []).append(item)
            try:
                result = await original(self, request, model, output_tokens, timeout)
                item.update(completed=True, input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                            candidate=result.output.get("content", ""))
                return result
            except ProviderFailure as error:
                item["error"] = str(error.code)
                raise
            finally:
                item["elapsed_ms"] = round(1000 * (perf_counter() - started))
        return complete

    ChatGateway.invoke = gateway
    clinical.aeducation = search
    OllamaProvider.complete_chat = wire(OllamaProvider.complete_chat)


async def native(client, messages, cap):
    start = perf_counter()
    chunks, done = [], {}
    result = {"message": "", "completed": False}
    try:
        async with asyncio.timeout(40), client.stream("POST", "/api/chat", json={
            "model": replay.MODEL, "messages": messages, "stream": True, "think": False, "keep_alive": 180,
            "options": {"num_ctx": 2048, "num_predict": cap, "num_gpu": 0},
        }) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if event.get("error"):
                    break
                chunks.append(event.get("message", {}).get("content", ""))
                if event.get("done"):
                    done = event
                    break
        result.update(message="".join(chunks), completed=bool(done), done_reason=done.get("done_reason"),
                      input_tokens=done.get("prompt_eval_count"), output_tokens=done.get("eval_count"))
    except (httpx.HTTPError, TimeoutError, ValueError) as error:
        result["error"] = type(error).__name__
    result["latency_ms"] = round(1000 * (perf_counter() - start))
    return result


async def through_gateway(clinical, chat, messages, text, prior, turn, cap):
    trace = {}
    token = STAGE.set(trace)
    started = perf_counter()
    answer = {"message": "", "trace": trace}
    try:
        request = ChatRequest(task=clinical.TASK, privacy="private", actor="fictional-isolation",
                              messages=messages, max_output_tokens=cap, response_schema=clinical.SCHEMA)
        reply = await chat.gateway().invoke(request)
        candidate = clinical.Proposal.model_validate_json(reply.message.content)
        answer["proposal"] = candidate.model_dump(exclude_defaults=True)
        episode = clinical.reconcile({"proposal": candidate, "previous": prior, "text": text,
                                     "profile": None, "turn": turn, "at": turn})["episode"]
        release = await clinical.clinical_reply({"proposal": candidate, "episode": episode, "turn": turn}, "en")
        answer.update(message=release["text"], release_route=release["_conversation_route"],
                      evidence=release.get("_reasoning_evidence"), state=episode.model_dump(exclude_none=True))
    except ProviderFailure as error:
        answer["error"] = str(error.code)
    finally:
        STAGE.reset(token)
    answer["latency_ms"] = round(1000 * (perf_counter() - started))
    return answer


def run(label):
    config, app = adaptive.isolated(f"isolation-{label}")
    from backend.agents import clinical_conversation as clinical
    from backend.providers import chat

    capture_runtime(clinical)
    with httpx.Client(base_url=replay.ORIGIN, trust_env=False, timeout=5) as client:
        tags = client.get("/api/tags").raise_for_status().json()["models"]
        assert any(row["name"] == replay.MODEL and row["digest"].removeprefix("sha256:") == replay.MODEL_DIGEST for row in tags)
        service = client.get("/api/version").raise_for_status().json()
        replay.write(HOME / f"isolated-runtime-{label}.json", {"ollama": service.get("version"), "model_manifest_sha256": replay.MODEL_DIGEST})
    source = replay.source_digest()
    if label == "baseline" and source != replay.read(P2 / "configuration.json")["source_sha256"]:
        raise ValueError("Run baseline isolation from the recorded V0.6.2 backend source.")
    rows = replay.read(BUNDLE / "development.json")["cases"]
    with adaptive.client(app, 50017) as client:
        for case in rows:
            path = HOME / "isolation" / label / f"{case['id']}.json"
            if path.exists():
                assert replay.read(path)["source_sha256"] == source
                continue
            replay.authorize_actor(client, case["id"])
            dialogue, conversation, prior = [], None, None
            async def compare(messages, text, number, cap, native_messages):
                async with httpx.AsyncClient(base_url=replay.ORIGIN, trust_env=False, timeout=40) as transport:
                    if number % 2:
                        a = await native(transport, native_messages, cap)
                        b = await through_gateway(clinical, chat, messages, text, prior, number, cap)
                    else:
                        b = await through_gateway(clinical, chat, messages, text, prior, number, cap)
                        a = await native(transport, native_messages, cap)
                return a, b

            for number, text in enumerate(case["turns"], 1):
                c, conversation = replay.submit(client, {"message": text}, conversation, case)
                structured = c["trace"].get("structured_messages")
                assert structured and len(c["trace"]["ollama"]) == 1, c.get("kind")
                facts = "\n".join(f"Patient turn {i}: {value}" for i, value in enumerate(case["turns"][:number], 1))
                a, b = asyncio.run(compare(structured, text, number, c["trace"]["ollama"][0]["output_cap"],
                                           [{"role": "system", "content": NATIVE_SYSTEM}, {"role": "user", "content": facts}]))
                dialogue.append({"patient": text, "A": a, "B": b, "C": c})
                state = c["state"].get("clinical_state")
                prior = clinical.Episode.model_validate(state) if state else None
            replay.write(path, {"case_id": case["id"], "source_sha256": source, "model": replay.MODEL,
                                "model_manifest_sha256": replay.MODEL_DIGEST, "context_tokens": 2048, "turns": dialogue})
            print(label, case["id"], len(dialogue), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", choices=("baseline", "candidate"))
    run(parser.parse_args().label)
