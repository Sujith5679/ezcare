"""EzCare's policy binding for the in-process EzCare Gateway."""

import json
from contextlib import asynccontextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from threading import Lock

from ezcare_gateway import (
    ChatGateway, ChatLimits, ChatModel, ChatRequest, ErrorCode, GroqProvider,
    OllamaProvider, ProviderFailure, TaskRoute,
)
from ezcare_gateway.healthcare import accept_request
from ezcare_gateway.privacy import minimize_content
from pydantic import ValidationError

from .. import config
from ..agents.clinical_output import accept_response
from ..agents.conversation import domain_allowed
from ..services.chat_progress import activity
from ..services.privacy import can_send, sensitive, subject_names
from ..services.record_access import validate as validate_record_access

identity = ContextVar("gateway_actor", default=lambda: "local-script")
PRIVATE_TASKS = ("medical", "planning", "intent", "evidence", "chart", "vision", "local_conversation",
                 "clinical_conversation")


class ProviderError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


class OnlineRevoked(ProviderError):
    pass


class LocalBusy(ProviderError):
    pass


_local_admission_lock = Lock()
_local_active = 0


async def invoke(request, private):
    """Keep CPU queueing outside Gateway timeouts and circuit accounting."""
    global _local_active
    if private:
        with _local_admission_lock:
            if _local_active >= config.OLLAMA_PRIVATE_CONCURRENCY:
                raise LocalBusy("On-device inference is busy. Try again shortly.")
            _local_active += 1
    try:
        return await gateway().invoke(request, activity, authorize=authorize_online)
    finally:
        if private:
            with _local_admission_lock:
                _local_active -= 1


class AuthorizedOllama:
    """Recheck immediately before every local Gateway attempt, including a retry."""

    def __init__(self, adapter):
        self.adapter = adapter

    async def chat_model_ids(self):
        return await self.adapter.chat_model_ids()

    async def complete_chat(self, request, model, output_tokens, timeout):
        validate_record_access()
        return await self.adapter.complete_chat(request, model, output_tokens, timeout)


@asynccontextmanager
async def authorized_ollama(origin, keep_alive):
    async with OllamaProvider(origin, keep_alive=keep_alive) as adapter:
        yield AuthorizedOllama(adapter)


def authorize_online():
    validate_record_access()
    return can_send()


def configured():
    if conversation_model().provider == "groq" and not config.GROQ_KEY:
        return "Set GROQ_API_KEY in .env and restart the app to enable Groq chat."
    return None


def medical_model():
    return config.LOCAL_MEDICAL_MODEL or (config.MODEL if config.PROVIDER == "ollama" else "")


NATIVE_TOOLS = config.PROVIDER == "groq" or config.flag(
    "OLLAMA_NATIVE_TOOLS", not config.MODEL.lower().startswith("medgemma")
)


def _configuration(path, name, model, medical, origin, credential, local_timeout, keep_alive, native):
    policy = json.loads(Path(path).read_text(encoding="utf-8")) if path else {}
    if set(policy) - {"limits", "models", "routes", "groq_allowlist"}:
        raise ValueError("Unrecognized Gateway policy fields.")
    models = {
        "general": dict(provider=name, model_id=model, capabilities=["text", "tools"] if native else ["text"],
                        max_output_tokens=800 if name == "groq" else 360,
                        context_size=4096, cpu_only=name == "ollama" and model.startswith("medgemma")),
    }
    if medical:
        models["medical"] = dict(provider="ollama", model_id=medical, capabilities=["text", "schema", "vision"],
                                 max_input_tokens=4096, max_output_tokens=220,
                                 context_size=2048, cpu_only=True)
    for alias, overrides in policy.get("models", {}).items():
        explicitly_registered = dict(models.get(alias, {}))
        explicitly_registered.update(overrides)
        models[alias] = explicitly_registered
    visible_models = {alias: ChatModel.model_validate(values) for alias, values in models.items()}
    free_models = set(policy.get("groq_allowlist", ["openai/gpt-oss-20b"]))
    if any(item.model_id not in free_models for item in visible_models.values() if item.provider == "groq"):
        raise ValueError("A Groq model is outside the configured model allowlist.")
    routes = {"conversation": {"models": ["general"], "timeout_seconds": 24 if name == "groq" else 40}}
    if medical:
        routes.update({task: {"models": ["medical"], "timeout_seconds": local_timeout, "private_only": True}
                       for task in PRIVATE_TASKS})
    for task, overrides in policy.get("routes", {}).items():
        if task not in {"conversation", *PRIVATE_TASKS}:
            raise ValueError("Unknown EzCare inference task.")
        routes.setdefault(task, {}).update(overrides)
        if task in PRIVATE_TASKS:
            routes[task]["private_only"] = True
    return ChatGateway(
        visible_models,
        {task: TaskRoute.model_validate(values) for task, values in routes.items()},
        {"groq": lambda: GroqProvider(credential), "ollama": lambda: authorized_ollama(origin, keep_alive)},
        limits=ChatLimits.model_validate(policy.get("limits", {})),
        request_hook=accept_request,
        response_hook=accept_response,
    )


_cached_gateway = lru_cache(maxsize=8)(_configuration)


def gateway():
    return _cached_gateway(
        config.GATEWAY_POLICY, config.PROVIDER, config.MODEL, medical_model(),
        config.OLLAMA.replace("://localhost", "://127.0.0.1"), config.GROQ_KEY,
        config.LOCAL_MEDICAL_TIMEOUT, config.OLLAMA_KEEP_ALIVE, NATIVE_TOOLS,
    )


def conversation_model():
    runtime = gateway()
    return runtime.models[runtime.routes["conversation"].models[0]]


def native_tools():
    return "tools" in conversation_model().capabilities


def task_model(task):
    runtime = gateway()
    route = runtime.routes.get(task)
    return runtime.models[route.models[0]].model_id if route else None


def _provider_error(code, local):
    if code == ErrorCode.CONFIGURATION_ERROR:
        if local:
            return "The local model is unavailable. Check `ollama list` and the configured model tag."
        return configured() or "The inference provider rejected access or the configured model."
    if code == ErrorCode.PROVIDER_UNAVAILABLE and local:
        return "Could not reach Ollama. Start your local server and check OLLAMA_BASE_URL in .env."
    return {
        ErrorCode.PROVIDER_UNAVAILABLE: "Could not reach Groq. Check your internet connection and try again.",
        ErrorCode.RATE_LIMITED: "The inference rate or concurrency limit was reached. Wait and try again.",
        ErrorCode.PROVIDER_TIMEOUT: "The inference provider timed out. Try again.",
        ErrorCode.POLICY_BLOCKED: "This request or result is outside the assistant's healthcare or privacy scope.",
        ErrorCode.INVALID_OUTPUT: "The inference provider returned an invalid response.",
        ErrorCode.INVALID_REQUEST: "The request exceeded the model budget or has unsupported fields.",
    }.get(code, "The inference provider could not complete this request.")


async def _invoke(messages, tools, *, task, private, response_schema=None, max_output_tokens=None):
    validate_record_access()
    if not private and any(sensitive(row["content"]) for row in messages if row["role"] != "system"):
        raise OnlineRevoked("Private information stays on this device.")
    if private:
        names = subject_names.get()()
        messages = [
            {**row, "content": minimize_content(row["content"], names=names)}
            if row["role"] != "system" else row
            for row in messages
        ]
    user_turns = [row["content"] for row in messages if row["role"] == "user"]
    contextual = len(user_turns) > 1 and any(domain_allowed(text, {}) for text in user_turns[:-1])
    if config.FICTIONAL_DEMO and not private:
        raise OnlineRevoked("Online inference is disabled in the fictional clinic.")
    try:
        request = ChatRequest.model_validate({
            "task": task, "privacy": "private" if private else "public", "actor": identity.get()(),
            "messages": messages, "tools": tools, "domain_followup": contextual,
            "response_schema": response_schema, "max_output_tokens": max_output_tokens,
        })
        reply = await invoke(request, private)
    except ProviderFailure as failure:
        raise ProviderError(_provider_error(failure.code, private), failure.code) from None
    except (ValidationError, OSError, ValueError, TypeError):
        raise ProviderError("The inference settings or request could not be validated.") from None
    validate_record_access()
    message = reply.message.model_dump(exclude_defaults=True)
    if private:
        message["content"] = minimize_content(message["content"], names=names)
    return {**message,
            "_gateway": {"provider": reply.provider, "model": reply.model_id}}


async def generate(messages, tools):
    if (reason := configured()) and len(gateway().routes["conversation"].models) == 1:
        raise ProviderError(reason)
    return await _invoke(messages, tools, task="conversation", private=conversation_model().provider != "groq")


async def local_medical(messages, *, response_schema=None, max_output_tokens=None, task="medical"):
    if not medical_model():
        raise ProviderError("No on-device medical model is configured.")
    return await _invoke(
        messages, [], task=task, private=True,
        response_schema=response_schema, max_output_tokens=max_output_tokens,
    )
