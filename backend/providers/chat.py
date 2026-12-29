import asyncio
import json
import re
from uuid import uuid4

import httpx

from .. import config
from ..services.chat_progress import activity


class ProviderError(Exception):
    pass


class OnlineRevoked(ProviderError):
    pass


def configured():
    if config.PROVIDER == "groq" and not config.GROQ_KEY:
        return "Set GROQ_API_KEY in .env and restart the app to enable Groq chat."
    return None


async def generate(messages, tools):
    error = configured()
    if error:
        raise ProviderError(error)
    return await generate_for(messages,tools,provider=config.PROVIDER,model=config.MODEL)


def medical_model():
    return config.LOCAL_MEDICAL_MODEL or (config.MODEL if config.PROVIDER == "ollama" else "")


async def local_medical(messages, *, response_schema=None, max_output_tokens=None):
    model = medical_model()
    if not model:
        raise ProviderError("No on-device medical model is configured.")
    try:
        async with asyncio.timeout(config.LOCAL_MEDICAL_TIMEOUT):
            return await generate_for(messages, [], provider="ollama", model=model,
                                      timeout=config.LOCAL_MEDICAL_TIMEOUT, response_schema=response_schema,
                                      max_output_tokens=max_output_tokens)
    except TimeoutError:
        raise ProviderError("The on-device model timed out.") from None


async def generate_for(messages, tools, *, provider, model, timeout=None, response_schema=None, max_output_tokens=None):
    if provider not in {"groq","ollama"}:
        raise ProviderError("Unknown inference provider.")
    groq = provider == "groq"
    endpoint = "https://api.groq.com/openai/v1/chat/completions" if groq else config.OLLAMA + "/api/chat"
    headers = {"Authorization": f"Bearer {config.GROQ_KEY}"} if groq else {}
    payload = {"model": model, "stream": False}
    if groq:
        payload.update(messages=messages, max_completion_tokens=800)
        if model.startswith("openai/gpt-oss-"):
            payload["reasoning_effort"] = "low"
        if tools:
            payload.update(tools=tools, parallel_tool_calls=False, tool_choice="auto")
    else:
        if re.search(r"(?:^|[-:])cloud(?:$|[-:])", model, re.I):
            raise ProviderError("Choose a locally installed Ollama model.")
        local = []
        names = {}
        for item in messages:
            row = {key: value for key, value in item.items() if key not in {"tool_call_id", "tool_calls"}}
            if item.get("tool_calls"):
                row["tool_calls"] = []
                for call in item["tool_calls"]:
                    function = call["function"]
                    names[call["id"]] = function["name"]
                    row["tool_calls"].append({"function": {**function, "arguments": json.loads(function["arguments"])}})
            if item["role"] == "tool":
                row["tool_name"] = names[item["tool_call_id"]]
            local.append(row)
        medgemma = model.lower().startswith("medgemma")
        payload.update(messages=local, keep_alive=config.OLLAMA_KEEP_ALIVE, options={
            "num_predict": max_output_tokens or (96 if response_schema else 360),
            "num_ctx": 2048 if medgemma else 4096,
        })
        if response_schema:
            payload["format"] = response_schema
        if medgemma:
            payload.update(think=False)
            payload["options"]["num_gpu"] = 0
        if tools:
            payload["tools"] = tools
    try:
        activity("online_model" if groq else "local_model")
        async with httpx.AsyncClient(timeout=timeout or (24 if groq else 75), trust_env=False, follow_redirects=False) as client:
            async with client.stream("POST", endpoint, headers=headers, json=payload) as response:
                if response.status_code in {401, 403}:
                    raise ProviderError("The inference provider rejected access. Check the configured key and endpoint.")
                if response.status_code == 429:
                    raise ProviderError("The inference provider rate limit was reached. Wait and try again.")
                if response.status_code == 404:
                    if not groq:
                        raise ProviderError("The local model is unavailable. Check `ollama list` and match CHAT_MODEL to an installed name.")
                    raise ProviderError("The configured model is unavailable. Check CHAT_MODEL and your provider.")
                response.raise_for_status()
                data = bytearray()
                async for block in response.aiter_bytes():
                    data.extend(block)
                    if len(data) > 500_000:
                        raise ProviderError("The inference response exceeded its size limit.")
        result = json.loads(data)
        if groq:
            choice = result["choices"][0]
            terminal = choice["finish_reason"]
            message = choice["message"]
            if terminal not in {"stop", "tool_calls"} or message.get("executed_tools"):
                raise ProviderError("The inference provider did not return a complete supported response.")
        else:
            message = result["message"]
            if result.get("done") is not True or result.get("done_reason") == "length":
                raise ProviderError("Ollama did not return a complete response.")
        if message.get("refusal"):
            raise ProviderError("The inference provider declined this request.")
        content = message.get("content") or ""
        calls = message.get("tool_calls") or []
        if not isinstance(content, str) or len(content) > 6000 or len(calls) > 4:
            raise ProviderError("The inference provider returned an unsupported response.")
        normalized = []
        seen = set()
        for call in calls:
            uid = call["id"] if groq else uuid4().hex
            name = call["function"]["name"]
            arguments = call["function"]["arguments"]
            if not groq:
                arguments = json.dumps(arguments, allow_nan=False)
            if (not isinstance(uid, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", uid)
                    or uid in seen or not isinstance(name, str)
                    or not re.fullmatch(r"[a-zA-Z0-9_]{1,64}", name)
                    or not isinstance(arguments, str) or len(arguments) > 1600):
                raise ProviderError("The inference provider returned an invalid tool call.")
            seen.add(uid)
            normalized.append({"id": uid, "type": "function", "function": {"name": name, "arguments": arguments}})
        return {"role": "assistant", "content": content, **({"tool_calls": normalized} if normalized else {})}
    except httpx.TimeoutException:
        raise ProviderError("The inference provider timed out. Try again.") from None
    except httpx.HTTPStatusError as exc:
        if not groq and exc.response.status_code in {400, 422} and tools:
            raise ProviderError("This Ollama model rejected tool calling. Set OLLAMA_NATIVE_TOOLS=false for direct chat.") from None
        raise ProviderError("The inference provider rejected the request. Check CHAT_MODEL and provider settings.") from None
    except httpx.HTTPError:
        if not groq:
            raise ProviderError("Could not reach Ollama. Start your local server and check OLLAMA_BASE_URL in .env.") from None
        raise ProviderError("Could not reach Groq. Check your internet connection and try again.") from None
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        raise ProviderError("The inference provider returned an invalid response.") from None


# MedGemma can be used for direct local chat. Native tools are selectable for tool-capable Ollama models.
NATIVE_TOOLS = config.PROVIDER == "groq" or config.flag(
    "OLLAMA_NATIVE_TOOLS", not config.MODEL.lower().startswith("medgemma")
)
