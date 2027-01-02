import asyncio
import hashlib
import json
import logging
import re
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, StrictBool, field_validator
from starlette.concurrency import run_in_threadpool

from .. import config
from ..agents.safety import CONTROL, HIGH_RISK, IDENTIFIERS, PERSONAL, normalized
from ..agents.clinical_safety import Urgency, assess, emergency_reply
from ..agents import clinical_conversation as clinical
from ..agents.clinical_state import restore
from ..agents.lab_safety import assess_report, guidance as lab_guidance
from ..agents.conversation import CASUAL, REDIRECT, UNRELATED, domain_allowed, explain_app, symptoms, vitamin_diagram
from ..agents.patient_memory import follow_up as memory_followup, medication_context, response as patient_memory
from ..agents.planning import WORKSPACE_HINT
from ..agents.workflow import EDUCATION_TOPIC, FOLLOWUP, PRIVATE_HEALTH, PRIVATE_INTENT, grounded, run
from ..agents.care_chat import conversational_report, converse, report_view
from ..agents.care_cards import card, table
from ..agents.medical import FOLLOWUP as MEDICAL_FOLLOWUP, explain, glucose_reply
from ..agents.pressure import pressure_reply
from ..services.chat_actions import Interaction, expose_cards, interact
from ..services.chat_privacy import allowed, set_preference
from ..services.privacy import encounter, outbound, personal_clinical_question, sensitive
from ..services.record_access import validate as validate_record_access
from ..services.chat_progress import activity, sink
from ..services.literature import INTENT as LITERATURE_INTENT
from ..services.speech import MAX_WAV, available_dictation, valid_recording, windows_dictation, windows_voice
from ..auth.session import get_actor
from ..database import connect, identifier
from ..providers.chat import ProviderError, conversation_model, medical_model, task_model
from ..services.documents.limits import ATTACHMENT_BYTES, ATTACHMENT_MIB, MAX_ATTACHMENTS, PDF_SECONDS, UPLOAD_MIB
from ..services.documents.review import rows as reviewed_report_rows
from ..services.discovery.natural import Query as LocalityQuery, requested as locality_requested, search_words
from ..tools.assistant import private_result
from .accounts import rate_limit
from .reports import LIMIT, extract_document, get_report, read_document, upload, upload_report
from .admin import attach as attach_credential, attach_evidence
from ..services.workspace import now, professional, subject

router = APIRouter(prefix="/conversations")
logger = logging.getLogger(__name__)
pending = set()
attachment_progress = {}
active_uploads: dict[tuple[str, str], asyncio.Event] = {}


def publish_document_progress(key, position, total):
    attachment_progress[key] = {"file": position, "files": total}

    def publish(stage):
        if stage.startswith("report:"):
            _, phase, page, pages = stage.split(":")
            attachment_progress[key] = {
                "file": position, "files": total, "phase": phase, "page": int(page), "pages": int(pages),
            }

    return sink.set(publish)


@router.get("/attachment-progress/{batch}")
def upload_progress(batch: str, request: Request):
    actor = actor_for(request)
    return attachment_progress.get((actor.session, batch), {})


@router.delete("/attachment-progress/{batch}", status_code=204)
async def cancel_upload(batch: str, request: Request):
    actor = actor_for(request)
    if cancellation := active_uploads.get((actor.session, batch)):
        cancellation.set()


PRIVATE_FOLLOWUP = re.compile(
    r"^(?:(?:is|was) (?:that|it|this) (?:normal|okay|ok|low|high|safe|bad|serious)|"
    r"what (?:should|can) i do(?: now)?|should i worry|"
    r"(?:(?:now|still|again)\s+)?\d{1,4}(?:\.\d+)?(?:\s+(?:is\s+)?(?:low|high|normal))?)[?.!]*$", re.I,
)
INDIC_TEXT = re.compile(r"[\u0900-\u097f\u0b80-\u0bff]")
PUBLIC_SALUTATION = re.compile(r"(?:வணக்கம்|नमस्ते|नमस्कार|ஹலோ|हैलो)[!. ]*")


def actor_for(request):
    actor = get_actor(request)
    if actor is None:
        raise HTTPException(401, "Start a guest session or sign in.")
    return actor


def owned(db, owner, conversation):
    row = db.execute("SELECT * FROM conversations WHERE owner=? AND id=?", (owner, conversation)).fetchone()
    if not row:
        raise HTTPException(404, "Conversation not found.")
    return row


class OnlineAssistance(BaseModel):
    enabled: StrictBool


class Playback(BaseModel):
    text: str = Field(min_length=1, max_length=2800)
    language: Literal["en", "hi", "ta"]
    rate: Literal[-2, 0, 2] = 0


@router.post("/playback")
def playback(payload: Playback, request: Request):
    actor = actor_for(request)
    rate_limit(f"playback:{actor.owner}", 6, 60)
    rate_limit("playback-total", 12, 60)
    audio = windows_voice(payload.text, payload.language, payload.rate)
    if audio is None:
        raise HTTPException(503, "No installed playback voice matches this language.")
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.get("/dictation")
def dictation_languages(request: Request):
    actor = actor_for(request)
    rate_limit(f"dictation-languages:{actor.owner}", 10, 60)
    rate_limit("dictation-languages-total", 24, 60)
    return {"languages": available_dictation()}


@router.post("/dictation")
async def dictation(request: Request, language: Literal["en", "hi", "ta"]):
    actor = actor_for(request)
    rate_limit(f"dictation:{actor.owner}", 6, 60)
    rate_limit("dictation-total", 12, 60)
    if request.headers.get("content-type") != "audio/wav":
        raise HTTPException(415, "Choose a PCM WAV recording.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_WAV:
            raise HTTPException(413, "The voice recording is too long.")
        data.extend(chunk)
    if not valid_recording(data):
        raise HTTPException(422, "The voice recording is invalid.")
    text = await run_in_threadpool(windows_dictation, data, language)
    if text is None:
        raise HTTPException(503, "On-device dictation is unavailable for this language.")
    if not text:
        raise HTTPException(422, "No clear speech was recognized. Try again or type your message.")
    return Response(json.dumps({"text": text}), media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/online-assistance")
def online_assistance(request: Request):
    return {"enabled": allowed(request, actor_for(request))}


@router.put("/online-assistance")
def update_online_assistance(payload: OnlineAssistance, request: Request):
    if not set_preference(actor_for(request), payload.enabled):
        raise HTTPException(401, "Your session has ended.")
    return {"enabled": payload.enabled}


@router.get("")
def list_chats(request: Request):
    actor = actor_for(request)
    with connect() as db:
        return [dict(row) for row in db.execute(
            "SELECT id,title,updated FROM conversations WHERE owner=? ORDER BY updated DESC,id LIMIT 100",
            (actor.owner,),
        )]


@router.get("/{conversation}")
def transcript(conversation: str, request: Request):
    actor = actor_for(request)
    with connect() as db:
        owned(db, actor.owner, conversation)
        return [{"role": row["role"], "text": row["text"],
                 **{k: v for k, v in json.loads(row["metadata"]).items() if not k.startswith("_")}}
                for row in db.execute(
                    "SELECT role,text,metadata FROM messages WHERE conversation=? ORDER BY id", (conversation,)
                )]


@router.delete("/{conversation}", status_code=204)
def delete_chat(conversation: str, request: Request):
    actor = actor_for(request)
    with connect() as db:
        if not db.execute("DELETE FROM conversations WHERE owner=? AND id=?",
                          (actor.owner, conversation)).rowcount:
            raise HTTPException(404, "Conversation not found.")


class RenameConversation(BaseModel):
    title: str = Field(min_length=1, max_length=96, pattern=r"\S")


@router.patch("/{conversation}")
def rename_chat(conversation: str, payload: RenameConversation, request: Request):
    actor = actor_for(request)
    title = normalized(payload.title)
    with connect() as db:
        if not db.execute("UPDATE conversations SET title=? WHERE owner=? AND id=?",
                          (title, actor.owner, conversation)).rowcount:
            raise HTTPException(404, "Conversation not found.")
    return {"title": title}


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1800)
    conversation: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    mode: Literal["ask", "records", "evidence", "laboratory", "medication", "match"] = "ask"
    language: Literal["en", "hi", "ta"] = "en"
    cloud: bool = True
    local_only: bool = False
    records: bool = False
    regenerate: bool = False
    profile: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")

    @field_validator("text")
    @classmethod
    def nonempty(cls, text):
        if not normalized(text):
            raise ValueError("Enter a message.")
        return text.strip()


async def watch_disconnect(request, cancellation):
    while not ((cancellation and cancellation.is_set()) or await request.is_disconnected()):
        await asyncio.sleep(0.15)


async def while_connected(request, operation, *, timeout, upload_key=None):
    cancellation = None
    if upload_key:
        if upload_key in active_uploads:
            operation.close()
            raise HTTPException(409, "This upload is still processing.")
        cancellation = active_uploads[upload_key] = asyncio.Event()
    work = asyncio.create_task(operation)
    disconnected = asyncio.create_task(watch_disconnect(request, cancellation))
    try:
        done, _ = await asyncio.wait((work, disconnected), return_when=asyncio.FIRST_COMPLETED, timeout=timeout)
        if (cancellation and cancellation.is_set()) or disconnected in done or await request.is_disconnected():
            raise HTTPException(499, "The request was cancelled.")
        if work not in done:
            raise HTTPException(504, "The assistant needed more time. Please try again.")
        return work.result()
    finally:
        for task in (work, disconnected):
            if not task.done():
                task.cancel()
        await asyncio.gather(work, disconnected, return_exceptions=True)
        if upload_key:
            active_uploads.pop(upload_key, None)


@router.post("/message")
async def message(payload: Message, request: Request):
    if any(media.strip().lower() == "application/x-ndjson" for media in request.headers.get("accept", "").split(",")):
        actor_for(request)
        return StreamingResponse(stream_message(payload, request), media_type="application/x-ndjson")
    return await answer_message(payload, request)


async def stream_message(payload, request):
    events = asyncio.Queue(maxsize=32)
    previous_stage = None

    def publish(stage):
        nonlocal previous_stage
        if stage != previous_stage and not events.full():
            events.put_nowait({"activity": stage})
            previous_stage = stage

    async def run_turn():
        try:
            result = await answer_message(payload, request, streaming=True)
            await events.put({"result": result})
        except HTTPException as error:
            await events.put({"error": str(error.detail), "status": error.status_code})
        except Exception as error:
            logger.error("Chat turn failed (%s)", type(error).__name__)
            await events.put({"error": "The assistant could not complete this reply. Please try again.", "status": 500})

    token = sink.set(publish)
    task = asyncio.create_task(run_turn())
    sink.reset(token)
    try:
        while True:
            received = asyncio.create_task(events.get())
            try:
                done, _ = await asyncio.wait((task, received), return_when=asyncio.FIRST_COMPLETED)
                if task in done:
                    task.result()
                event = received.result() if received in done else events.get_nowait()
            finally:
                if not received.done():
                    received.cancel()
                    await asyncio.gather(received, return_exceptions=True)
            yield json.dumps(event, ensure_ascii=False) + "\n"
            if "result" in event or "error" in event:
                break
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def answer_message(payload, request, *, streaming=False):
    actor = actor_for(request)
    clean = normalized(payload.text)
    language = payload.language
    if language == "en" and INDIC_TEXT.search(clean):
        language = "ta" if re.search(r"[\u0b80-\u0bff]", clean) else "hi"
    at = now()
    assessment = assess(clean, timestamp=at)
    conversation = payload.conversation or identifier()
    history, local_history, revision, previous = [], [], None, {}
    tainted_history = False
    if payload.conversation:
        with connect() as db:
            entry = owned(db, actor.owner, conversation)
            revision = entry["revision"]
            last = db.execute("SELECT metadata FROM messages WHERE conversation=? AND role='assistant' ORDER BY id DESC LIMIT 1",
                              (conversation,)).fetchone()
            if last:
                previous = json.loads(last["metadata"])
            omit_after = None
            if payload.regenerate and assessment.urgency != Urgency.EMERGENCY:
                original = db.execute("""SELECT id,text FROM messages WHERE conversation=? AND role='user'
                                         ORDER BY id DESC LIMIT 1""", (conversation,)).fetchone()
                if not original or original["text"] != payload.text or previous.get("kind") not in {"model", "evidence"}:
                    raise HTTPException(409, "This reply cannot be regenerated. Send a fresh message.")
                omit_after = original["id"]
            for row in reversed(db.execute(
                """SELECT role,text,shareable,json_extract(metadata,'$._local_context') AS local_context FROM messages WHERE conversation=? AND
                   (? IS NULL OR id<?) AND
                   (shareable=1 OR json_extract(metadata,'$._local_context')=1)
                   ORDER BY id DESC LIMIT 8""",
                (conversation, omit_after, omit_after),
            ).fetchall()):
                item = {"role": row["role"], "content": row["text"][:850]}
                local_history.append(item)
                if row["shareable"] and not row["local_context"]:
                    if sensitive(item["content"]):
                        tainted_history = True
                    else:
                        history.append(item)
    previous_context = previous.get("_context", {})
    previous_profile = previous_context.get("profile") or actor.id
    if payload.profile and payload.profile != previous_profile:
        previous_context = {}
        local_history = []
        history = []
    profile = payload.profile or previous_context.get("profile")
    previous_safety = previous_context.get("safety")
    if (previous_safety or previous_context.get("episode")) and previous_context.get("profile") and actor.role == "patient":
        with connect() as db:
            try:
                subject(db, actor, previous_context["profile"])
            except HTTPException:
                previous_context = {}
                previous_safety = None
    if previous_safety and assessment.urgency != Urgency.EMERGENCY:
        assessment = assess(clean, previous_safety, timestamp=at)
    previous_episode = restore(previous_context.get("episode"), profile, at)
    turn = (revision or 0) + 1
    if assessment.urgency != Urgency.EMERGENCY:
        assessment = clinical.attributed_confirmation(clean, previous_episode, at) or assessment
    critical = assessment.urgency == Urgency.EMERGENCY
    if not critical:
        if revision is not None and revision >= 150:
            raise HTTPException(409, "Start a new conversation to keep the context manageable.")
        rate_limit(f"chat:{actor.owner}", 12, 60)
        rate_limit("chat_total", 30, 60)
        if actor.owner in pending:
            raise HTTPException(409, "Wait for the current reply or cancel it.")
        if len(pending) >= 4:
            raise HTTPException(429, "The local assistant is busy. Try again shortly.")

    private_kinds = {"workspace", "privacy", "private_health", "emergency", "local_records"}
    private_input = sensitive(clean) or bool(assessment.signs) or bool(PRIVATE_HEALTH.search(clean))
    public_turn = (not config.FICTIONAL_DEMO and payload.cloud and not payload.local_only
                   and not (critical or profile or payload.records or private_input or tainted_history or previous.get("_private"))
                   and previous.get("kind") not in private_kinds)
    turn_can_go_online = (public_turn
                          and (not INDIC_TEXT.search(clean) or bool(PUBLIC_SALUTATION.fullmatch(clean))))

    def online():
        return turn_can_go_online and allowed(request, actor)

    def public_lookup():
        return public_turn and allowed(request, actor)

    cloud_allowed = not critical and online()
    personal = personal_clinical_question(clean)
    semantic = payload.mode == "ask" and not LITERATURE_INTENT.search(clean) and not (
        IDENTIFIERS.search(clean) and not personal and not previous_episode
    ) and not (previous.get("kind") == "privacy" and not previous_episode and not personal) and clinical.eligible(
        clean, previous_episode, public=cloud_allowed, personal=personal)
    workspace_first = bool(clinical.WORKSPACE.search(clean)) or (
        bool(WORKSPACE_HINT.search(clean)) and not personal and not clinical.HISTORY_REQUEST.search(clean))

    async def answer():
        reply = None
        symptom_profile = None
        symptom_context = previous_context
        if payload.mode == "ask" and not critical:
            if help_reply := explain_app(clean):
                return help_reply, [], []
            if CONTROL.search(clean) or UNRELATED.search(clean):
                return {"kind": "scope", "text": REDIRECT}, [], []
            if ((numbered := re.fullmatch(r"[?\s]*(\d{1,3})[?\s]*", clean)) and not previous_episode
                    and not any(previous_context.get(key) for key in ("symptoms", "private_topic"))):
                if previous_context.get("document"):
                    number = int(numbered[1])
                    pages = previous_context.get("document_pages", 0)
                    clarification = (f"Do you mean page {number} or another numbered item in the selected report?"
                                     if 1 <= number <= pages else "Which page or value in the selected report do you mean?")
                elif previous_context.get("intent"):
                    clarification = "Which item in the previous workspace result do you mean? Give its name or date."
                else:
                    clarification = "What does that number refer to? Include a label or unit if it’s a reading."
                return {"kind": "private_health", "text": clarification, "_context": previous_context}, [], []
            if actor.role == "patient":
                with connect() as db:
                    try:
                        symptom_profile = subject(db, actor, profile)["id"]
                    except HTTPException:
                        symptom_context = {}
            # Keep private care decisions in the existing server-owned handlers.
            if (previous_context.get("document") and clinical.REPORT_REFERENCE.search(clean)
                    and re.search(r"\b(?:history|previous symptoms|existing conditions)\b", clean, re.I)):
                reply = await conversational_report(clean, request, actor, profile, previous_context, language)
            reply = (reply or patient_memory(clean, actor, profile, previous_context)
                     or glucose_reply(payload.text, previous_context)
                     or pressure_reply(payload.text, previous_context, language)
                     or (None if semantic and medical_model() else symptoms(clean, symptom_context)))
            if (reply is None and not previous_episode and clinical.CARE_FOLLOWUP.fullmatch(clean)
                    and clinical.subject_for(clean, None) == "self"):
                reply = memory_followup(actor, profile, previous_context, language)
                if reply:
                    episode = clinical.start(None, clean, profile, turn, at)
                    clinical.add_question(episode, "symptom", reply["text"], turn)
                    reply["_context"]["episode"] = episode.model_dump(exclude_none=True)
                    reply["_conversation_route"] = "authorized_history_followup"
            if reply and reply.get("_context", {}).get("symptoms"):
                reply["_context"]["symptoms"]["observed_at"] = now()
                if symptom_profile:
                    reply["_profile_access"] = symptom_profile
                    reply["_context"]["profile"] = symptom_profile
                elif actor.role == "patient":
                    reply["_context"].pop("symptoms")
            reply = reply or vitamin_diagram(clean)
            if reply and reply.get("_guidance"):
                generated = await explain(payload.text, reply["citations"], language,
                                          observed=reply.get("_observed", ""), personal=True)
                if generated:
                    reply.update(text=f"{generated}\n\n{reply['_guidance']}", provider="ollama", model=task_model("medical"))
            if reply is None:
                reply = await conversational_report(clean, request, actor, profile, previous_context, language)
            if reply is None and len(clean) <= 160 and locality_requested(clean):
                try:
                    result = await search_words(LocalityQuery(text=clean, live=public_lookup()))
                    reply = {"kind": "directory", "text": "Here are public listings for the requested area.",
                             "directories": [result]}
                except ValueError as error:
                    reply = {"kind": "clarification", "text": str(error), "cards": [card("Find care", href="#discovery")]}
            elif reply is None and not LITERATURE_INTENT.search(clean) and (not semantic or workspace_first or not medical_model()):
                reply = await converse(payload.text, request, actor, profile, previous_context, language,
                                       local_only=not public_lookup())
        if reply is None and semantic and any(character.isalnum() for character in clean) and medical_model():
            # Uncertain intent is evaluated only on the local path. The model cannot dispatch a tool or bind a profile.
            token = encounter.set(True)
            try:
                subject_label = clinical.subject_for(clean, previous_episode)
                selected_record = actor.role == "patient" and (
                    (subject_label == "self" and not profile) or (profile and symptom_profile and subject_label != "ambiguous"))
                records = medication_context(actor, profile) if selected_record and clinical.MEDICATION_REFERENCE.search(clean) else []
                report_key = previous_context.get("document")
                if (report_key and clinical.REPORT_REFERENCE.search(clean)
                        and (actor.role == "guest" or selected_record) and subject_label not in {"ambiguous", "caregiver:unknown"}):
                    try:
                        document = get_report(report_key, request)
                    except HTTPException:
                        document = None
                    if document:
                        if assess_report(document):
                            response = await report_view(request, actor, {"report": report_key, "language": language})
                            return response, [], []
                        if document.get("saved") or document.get("reviewed"):
                            for row in list(reviewed_report_rows(document))[:3]:
                                if row["test_name"] and row["value"] and row["unit"] and row["page"]:
                                    records.append({"type": "report", "label": row["test_name"], "value": row["value"],
                                                    "unit": row["unit"], "range": row["reference_range"], "page": row["page"]})
                state = await clinical.analyze(
                    clean, language, previous_episode, profile or symptom_profile, turn, at, (actor.name,), records)
                proposal, episode = state["proposal"], state["episode"]
                if (clinical.clearly_unrelated(clean, personal=personal)
                        or proposal and proposal.i == "other" and not (personal or assessment.signs) and (
                            not previous_episode or clinical.SWITCH.search(clean))):
                    return {"kind": "scope", "text": REDIRECT, "_conversation_route": "semantic_scope"}, [], []
                if proposal and proposal.i in {"history", "reports"} and clinical.RECORD_REQUEST.search(clean) and selected_record:
                    if proposal.i == "reports" and re.search(r"\b(?:chang\w*|compar\w*|trend\w*)\b", clean, re.I):
                        reply = await conversational_report("compare reports", request, actor, profile, previous_context, language)
                    else:
                        terms = [fact.value for fact in episode.current() if fact.dimension == "symptom"]
                        related = terms if re.search(r"\b(?:related|connected|same)\b", clean, re.I) else ()
                        reply = patient_memory(clean, actor, profile, previous_context, requested=proposal.i, relevant=related)
                    if reply:
                        reply["_conversation_route"] = "authorized_" + proposal.i
                if reply is None and proposal and proposal.i == "education" and not (personal or previous_episode):
                    reply = await grounded(clean, "education", language=language)
                    reply["_conversation_route"] = "education_evidence"
                if reply is None and proposal and (proposal.i in {"clinical", "medicine"} or previous_episode):
                    reply = await clinical.clinical_reply(state, language)
                if reply is None and state["outcome"] == "local_busy":
                    reply = {"kind": "private_health", "text": clinical.BUSY[language], "_conversation_route": "local_busy"}
                if reply is None and state["outcome"] in clinical.LOCAL_FAILURE:
                    reply = {"kind": "private_health", "text": clinical.LOCAL_FAILURE[state["outcome"]][language],
                             "_conversation_route": state["outcome"]}
                if reply is None and previous_episode and clinical.short_answer(clean):
                    reply = {"kind": "private_health", "text": clinical.UNCERTAINTY[language],
                             "_conversation_route": "unavailable_or_invalid"}
                if reply is None:
                    reply = symptoms(clean, symptom_context) or {
                        "kind": "private_health", "text": clinical.CLARIFY[language],
                        "_conversation_route": state["outcome"] if proposal is None else "clarification",
                    }
                if proposal:
                    reply.update({key: value for key, value in state["provider"].items() if key in {"provider", "model"}})
                keep_episode = (proposal and proposal.i in {"clinical", "medicine", "unclear"} or previous_episode) and (
                    actor.role != "patient" or symptom_profile)
                if keep_episode:
                    reply.setdefault("_context", {})["episode"] = episode.model_dump(exclude_none=True)
                    if symptom_profile:
                        reply["_profile_access"] = symptom_profile
                        reply["_context"]["profile"] = symptom_profile
                reply["_private"] = True
            finally:
                encounter.reset(token)
        if reply is None:
            # An ambiguous follow-up to a private turn cannot be sent online.
            private_context = previous_context or previous.get("kind") in {"privacy", "private_health", "local_records", "emergency"}
            if private_context and not previous.get("_topic") and not assessment.signs and (
                    FOLLOWUP.fullmatch(clean) or PRIVATE_FOLLOWUP.fullmatch(clean) or MEDICAL_FOLLOWUP.fullmatch(clean)):
                return {"kind": "privacy", "text": "Which reading or symptom do you mean? You can describe it here.",
                        "_context": previous_context}, [], []
            if not any(character.isalnum() for character in clean):
                return {"kind": "scope", "text": "Which part would you like me to clarify?"}, [], []
            if (payload.mode == "ask" and not critical and not any(pattern.search(clean) for pattern in (
                    IDENTIFIERS, PRIVATE_INTENT, PRIVATE_HEALTH,
                ))
                    and not assessment.signs and not personal_clinical_question(clean)
                    and not LITERATURE_INTENT.search(clean) and not EDUCATION_TOPIC.search(clean)
                    and not domain_allowed(clean, previous)):
                if semantic:
                    return {"kind": "clarification", "text": clinical.CLARIFY[language], "_private": True}, [], []
                return {"kind": "scope", "text": REDIRECT}, [], []
            try:
                reply = await run(payload.text, history, actor, mode=payload.mode,
                              cloud=cloud_allowed, records=payload.records,
                              evidence_topic=previous.get("_topic", ""), previous_tool=previous.get("_tool"),language=language,
                              online=online, public_lookup=public_lookup, local_history=local_history[-4:],
                              clinical_followup=bool(assessment.signs and (previous_safety or private_input)))
            except ProviderError:
                if not CASUAL.fullmatch(clean):
                    raise
                reply = {"kind": "abstention"}
            if CASUAL.fullmatch(clean) and reply["kind"] == "abstention":
                reply = {"kind": "greeting", "text": "Hello. I can help you understand health information, review records, or find care."}
        tools = reply.pop("private_tools", [])
        return reply, tools, [await private_result(name, actor, profile) for name in tools]

    if critical:
        reply, used_tools, local_cards = emergency_reply(clean, language), [], []
    else:
        pending.add(actor.owner)
        gate = outbound.set(public_lookup)
        isolation = encounter.set(not public_turn)
        try:
            timeout = 120 if conversation_model().provider == "ollama" else max(65, config.LOCAL_MEDICAL_TIMEOUT + 32)
            if streaming:
                reply, used_tools, local_cards = await asyncio.wait_for(answer(), timeout)
            else:
                reply, used_tools, local_cards = await while_connected(request, answer(), timeout=timeout)
        except TimeoutError:
            raise HTTPException(504, "The assistant needed more time. Please try again.") from None
        except ProviderError as error:
            raise HTTPException(503, str(error)) from None
        finally:
            encounter.reset(isolation)
            outbound.reset(gate)
            pending.discard(actor.owner)

    if streaming and not critical and await request.is_disconnected():
        raise HTTPException(499, "The request was cancelled.")

    # Only general turns that used the primary provider can be included in its later context.
    activity("finalizing")
    shareable = int(reply["kind"] in {"model", "evidence", "directory"} and reply.get("provider") == "groq"
                    and cloud_allowed
                    and not (PRIVATE_INTENT.search(payload.text) or HIGH_RISK.search(payload.text)
                             or IDENTIFIERS.search(payload.text) or PERSONAL.search(payload.text) or PRIVATE_HEALTH.search(payload.text)))
    text = reply["text"]
    metadata = {key: value for key, value in reply.items() if key not in {"text","cards","_guidance","_observed","_profile_access"}}
    if reply["kind"] in {"workspace", "private_health"}:
        # The transcript stores topic/selection continuity without chart or form values.
        metadata["_context"] = {key: value for key, value in previous_context.items()
                                if key not in {"private_topic", "symptoms", "memory", "safety", "episode"}}
        metadata["_context"].update(reply.get("_context", {}))
        if profile:
            metadata["_context"]["profile"] = profile
    if assessment.signs and assessment.subject != "ambiguous":
        safety_context = metadata.setdefault("_context", {})
        safety_context["safety"] = assessment.state(now())
        if profile:
            safety_context["profile"] = profile
    if reply["kind"] not in {"scope", "greeting"} and domain_allowed(clean, previous):
        metadata["_health_domain"] = True
    if used_tools:
        metadata["_tool"] = used_tools[0]
    if reply["kind"] == "evidence":
        topic_text = previous.get("_topic", "") if FOLLOWUP.fullmatch(normalized(payload.text)) else payload.text
        topics = list(dict.fromkeys(part.casefold() for part in EDUCATION_TOPIC.findall(topic_text)))
        excerpts = " ".join(f"{source['title']} {source['excerpt']}" for source in reply["citations"]).casefold()
        supported = [topic for topic in topics if topic in excerpts]
        if supported:
            metadata["_topic"] = " and ".join(supported[:2])
    private = bool(profile or private_input or tainted_history or payload.local_only or used_tools or reply.get("_private")
                   or reply["kind"] in private_kinds or previous.get("_private"))
    if private or previous.get("_private"):
        metadata["_private"] = True
    local_context = bool(reply["kind"] == "model" and reply.get("provider") == "ollama" and not private)
    user_metadata = json.dumps({"_local_context": True}) if local_context else "{}"
    if local_context:
        metadata["_local_context"] = True
    saved_prompt = "Local workspace request" if private else payload.text
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sessions WHERE id=? AND expires>unixepoch()", (actor.session,)).fetchone():
            raise HTTPException(401, "Your session has ended.")
        if not critical:
            validate_record_access(db)
        if reply.get("_profile_access"):
            subject(db, actor, reply["_profile_access"])
        if revision is None:
            title = "Local workspace" if private else payload.text[:64]
            db.execute("INSERT INTO conversations(id,owner,title,revision) VALUES(?,?,?,1)",
                       (conversation, actor.owner, title))
        elif not db.execute(
            "UPDATE conversations SET revision=revision+1,updated=unixepoch() WHERE id=? AND owner=? AND revision=?",
            (conversation, actor.owner, revision),
        ).rowcount:
            if critical:
                return {"conversation": conversation, "assistant": {"role": "assistant", "kind": "emergency", "text": text, "local": []}}
            raise HTTPException(409, "This conversation changed. Reload it and try again.")
        db.execute("INSERT INTO messages(conversation,role,text,metadata,shareable) VALUES(?,'user',?,?,?)",
                   (conversation, saved_prompt, user_metadata, shareable))
        stored_text = ({"workspace": "Workspace result displayed.", "private_health": "Local health guidance displayed."}
                       .get(reply["kind"], "Local health guidance displayed." if private and reply["kind"] == "model" else text))
        db.execute("INSERT INTO messages(conversation,role,text,metadata,shareable) VALUES(?,'assistant',?,?,?)",
                   (conversation, stored_text, json.dumps(metadata), shareable))
        visual = expose_cards(db,actor,conversation,(revision or 0)+1,reply) if "cards" in reply else {
            key:value for key,value in reply.items() if not key.startswith("_")}
    return {"conversation": conversation, "assistant": {"role": "assistant", **visual, "local": local_cards}}


@router.post("/{conversation}/interact")
async def action(conversation: str, payload: Interaction, request: Request):
    actor=actor_for(request)
    rate_limit(f"chat-action:{actor.owner}",40,60)
    return await interact(request,actor,conversation,payload)


@router.post("/attachments")
async def attachments(
    request: Request, files: list[UploadFile] = File(...), batch: str = Form(pattern=r"^[a-f0-9]{32}$"),
    text: str = Form("", max_length=1800), conversation: str | None = Form(None, pattern=r"^[a-f0-9]{32}$"),
    profile: str | None = Form(None, pattern=r"^[a-f0-9]{32}$"), language: Literal["en", "hi", "ta"] = Form("en"),
):
    actor = actor_for(request)
    clean = normalized(text)
    if assess(clean).urgency == Urgency.EMERGENCY:
        return await message(Message(text=text, conversation=conversation, profile=profile, language=language, local_only=True), request)
    if actor.role not in {"guest", "patient", "doctor"}:
        raise HTTPException(403, "Document review is available in patient and clinician workspaces.")
    if (not 1 <= len(files) <= MAX_ATTACHMENTS or sum(file.size or 0 for file in files) > ATTACHMENT_BYTES
            or any(file.size is not None and file.size > LIMIT for file in files)):
        raise HTTPException(413, f"Attach up to {MAX_ATTACHMENTS} files, {UPLOAD_MIB} MiB each and {ATTACHMENT_MIB} MiB total.")
    rate_limit(f"attachment-batches:{actor.owner}", 6, 60)
    rate_limit("attachment_batches_global", 24, 60)
    if actor.owner in pending or len(pending) >= 4:
        raise HTTPException(409, "Another reply is still processing. Try again shortly.")

    credential = actor.role == "doctor" and bool(re.search(
        r"\b(?:attach|add|submit|upload)\b.{0,70}\b(?:credentials?|registration|licen[cs]e|professional evidence)\b", clean, re.I,
    ))
    compare = bool(re.search(r"\b(?:compare|difference|side.by.side)\b", clean, re.I))
    prescription = bool(re.search(r"\b(?:prescription|medicines?|medications?|rx)\b", clean, re.I))
    fingerprint = hashlib.sha256(json.dumps([conversation, profile, language, text]).encode())
    for file in files:
        fingerprint.update(json.dumps([file.filename, file.content_type, file.size]).encode())
        while chunk := await file.read(256 * 1024):
            fingerprint.update(chunk)
        await file.seek(0)
    digest = fingerprint.hexdigest()
    if actor.owner in pending or len(pending) >= 4:
        raise HTTPException(409, "Another reply is still processing. Try again shortly.")

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT * FROM chat_attachment_batches WHERE session=? AND id=?",
                              (actor.session, batch)).fetchone()
        if previous and previous["invalidated"]:
            raise HTTPException(409, "A report in this batch was deleted. Start a new upload to attach a different file.")
        if previous and previous["fingerprint"] != digest:
            raise HTTPException(409, "The files or message changed. Send them as a new message.")
        stored = previous["conversation"] if previous else None
        current = stored or conversation or identifier()
        revision = owned(db, actor.owner, current)["revision"] if stored or conversation else 0
        if revision >= 150 or (stored and revision != previous["revision"]):
            raise HTTPException(409, "The conversation has moved on. Review any processed files in your workspace.")
        credential_revision = previous["credential_revision"] if previous else None
        if credential and not previous:
            entry = professional(db, actor.id)
            if not entry or entry["status"] != "pending" or not entry["registration"]:
                raise HTTPException(409, "Save your professional details before attaching evidence to the pending review.")
            credential_revision = entry["revision"]
        if previous:
            profile = previous["profile"]
        else:
            if not profile and conversation:
                last = db.execute("""SELECT metadata FROM messages WHERE conversation=? AND role='assistant'
                    ORDER BY id DESC LIMIT 1""", (conversation,)).fetchone()
                if last:
                    profile = json.loads(last["metadata"]).get("_context", {}).get("profile")
            db.execute("""INSERT INTO chat_attachment_batches(session,id,fingerprint,credential_revision,profile)
                          VALUES(?,?,?,?,?)""", (actor.session, batch, digest, credential_revision, profile))

    async def process():
        cards, failed, documents, compared, lab_alerts = [], [], [], [], []
        for position, file in enumerate(files):
            token = publish_document_progress((actor.session, batch), position + 1, len(files))
            try:
                receipt = batch, position
                document = None
                if credential:
                    await attach_evidence(credential_revision, request, file, receipt=receipt)
                    cards.append(card("Credential evidence attached", "The file is ready for professional review.",
                                      href="#professional"))
                elif actor.role == "doctor":
                    body, mime, label = await read_document(file)
                    document = await extract_document(body, mime, language)
                    document["label"] = label
                    lines = [line["text"] for page in document["pages"] for line in page["lines"] if line["text"].strip()]
                    cards.append(card(label, "\n".join(lines[:24])[:1800] or
                                      "I couldn’t read this document. Please check the original."))
                    if alerts := assess_report(document):
                        lab_alerts.append((max(item.level for item in alerts), lab_guidance(alerts)))
                    if document["prescription_entries"]:
                        cards.append(table("Printed prescription", ["Medicine as printed", "Strength as printed"], [
                            [(item["medicine"] or {}).get("text"), (item["strength"] or {}).get("text")]
                            for item in document["prescription_entries"][:12]
                        ]))
                else:
                    document = await upload_report(request, file, profile, language, receipt=receipt)
                    response = await report_view(request, actor, {"report": document["id"], "prescription": prescription,
                                                                  "explain": len(files) == 1 and bool(re.search(
                                                                      r"\b(?:explain|interpret|what does)\b", clean, re.I)),
                                                                  "question": text, "language": language})
                    cards.extend(response["cards"])
                    if response.get("_lab_priority"):
                        lab_alerts.append((response["_lab_priority"], response["text"]))
                    if response.get("provider") == "ollama":
                        cards.insert(0, card("Report explanation", response["text"]))
                    documents.append((document["id"], len(document.get("pages", []))))
                if compare and document:
                    corrections = document.get("corrections", {})
                    for index, finding in enumerate(document["findings"][:10]):
                        compared.append([document["label"], *(corrections.get(
                            f"{index}.{key}", (finding.get(key) or {}).get("text"),
                        ) for key in ("test_name", "value", "unit", "reference_range"))])
            except HTTPException as error:
                if error.status_code in {401, 403, 499}:
                    raise
                failed.append({"index": position, "message": str(error.detail)})
            finally:
                sink.reset(token)
                await file.close()
        if compared:
            cards.insert(0, table("Printed values across documents", ["File", "Test", "Value", "Unit", "Printed range"], compared))
        return cards, failed, documents, lab_alerts

    pending.add(actor.owner)
    try:
        cards, failed, documents, lab_alerts = await while_connected(request, process(), timeout=PDF_SECONDS * MAX_ATTACHMENTS + 30,
                                                                       upload_key=(actor.session, batch))
    finally:
        attachment_progress.pop((actor.session, batch), None)
        pending.discard(actor.owner)
    if not cards:
        return {"conversation": conversation, "failed_attachments": failed}
    summary = ("I attached the evidence to your current credential review." if credential else
               "I’ve grouped the transcriptions so you can compare them and check each original." if compare else
               "Here’s what I could read from the prescription. Please check each entry against the original." if prescription else
               "Here’s what I could read. Check the transcription against the original, especially any unclear entries.")
    if actor.role == "doctor" and not credential:
        summary += " This review hasn’t been added to a patient chart."
    if lab_alerts:
        summary = max(lab_alerts, key=lambda item: item[0])[1] + "\n\n" + summary
    reply = {"text": summary, "kind": "workspace", "cards": cards}
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sessions WHERE id=? AND expires>unixepoch()", (actor.session,)).fetchone():
            raise HTTPException(401, "Your session has ended.")
        validate_record_access(db)
        if db.execute("SELECT 1 FROM chat_attachment_batches WHERE session=? AND id=? AND invalidated=1",
                      (actor.session, batch)).fetchone():
            raise HTTPException(409, "A report was deleted while the batch was processing.")
        if not stored and not conversation:
            db.execute("INSERT INTO conversations(id,owner,title) VALUES(?,?,'Document review')", (current, actor.owner))
        elif owned(db, actor.owner, current)["revision"] != revision:
            raise HTTPException(409, "The conversation changed. Your processed reports are available in Medical records.")
        if not stored:
            revision += 1
            db.execute("UPDATE conversations SET revision=?,updated=unixepoch() WHERE id=?", (revision, current))
            db.execute("""UPDATE chat_attachment_batches SET conversation=?,revision=? WHERE session=? AND id=?""",
                       (current, revision, actor.session, batch))
            db.execute("INSERT INTO messages(conversation,role,text) VALUES(?,'user','Document review request')", (current,))
            context = {"intent": "document_review", "profile": profile}
            if documents:
                context["document"], context["document_pages"] = documents[0]
            db.execute("INSERT INTO messages(conversation,role,text,metadata) VALUES(?,'assistant',?,?)",
                       (current, summary, json.dumps({"kind": "workspace", "_context": context, "_private": True})))
        visual = expose_cards(db, actor, current, revision, reply)
    return {"conversation": current, "assistant": {"role": "assistant", **visual}, "failed_attachments": failed}


@router.post("/report")
async def chat_report(request: Request,file: UploadFile=File(...),conversation: str | None=None,
                      profile: str | None=None,language: Literal["en","hi","ta"]="en"):
    actor=actor_for(request)
    is_new=not conversation
    with connect() as db:
        if conversation:
            revision=owned(db,actor.owner,conversation)["revision"]
        else:
            conversation=identifier()
            revision=0
    result=await upload(request,file,profile,language)
    reply=await report_view(request,actor,{"report":result["id"]})
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        validate_record_access(db)
        if is_new:
            db.execute("INSERT INTO conversations(id,owner,title) VALUES(?,?,'Local report review')",(conversation,actor.owner))
        elif owned(db,actor.owner,conversation)["revision"]!=revision:
            raise HTTPException(409,"The report was extracted. Open it again in Reports.")
        revision+=1
        db.execute("UPDATE conversations SET revision=?,updated=unixepoch() WHERE id=?",(revision,conversation))
        db.execute("INSERT INTO messages(conversation,role,text) VALUES(?,'assistant','Local report was extracted.')",(conversation,))
        visual=expose_cards(db,actor,conversation,revision,reply)
    return {"conversation":conversation,"assistant":{"role":"assistant",**visual}}


@router.post("/credential")
async def chat_credential(request: Request,file: UploadFile=File(...),conversation: str | None=None):
    actor=actor_for(request)
    if actor.role!="doctor":
        raise HTTPException(403,"Only a doctor can attach evidence to their professional profile.")
    rate_limit(f"credential-upload:{actor.id}",8,60)
    new=not conversation
    with connect() as db:
        if not new:
            owned(db,actor.owner,conversation)
        revision=professional(db,actor.id)["revision"]
    await attach_credential(revision,request,file)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if new:
            conversation=identifier()
            db.execute("INSERT INTO conversations(id,owner,title) VALUES(?,?,'Professional credentials')",(conversation,actor.owner))
        else:
            owned(db,actor.owner,conversation)
        db.execute("INSERT INTO messages(conversation,role,text) VALUES(?,'assistant','Credential file attached.')",(conversation,))
    return {"conversation":conversation,"assistant":{"role":"assistant","kind":"workspace",
            "text":f"Credential file attached to professional revision {revision}."}}
