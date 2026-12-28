import asyncio
import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from .. import config
from ..agents.safety import EMERGENCY, HIGH_RISK, IDENTIFIERS, PERSONAL, normalized
from ..agents.workflow import EDUCATION_TOPIC, FOLLOWUP, PRIVATE_INTENT, run
from ..auth.session import get_actor
from ..database import connect, identifier
from ..providers.chat import ProviderError
from ..tools.assistant import private_result
from .accounts import rate_limit

router = APIRouter(prefix="/conversations")
pending = set()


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


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=1800)
    conversation: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    mode: Literal["ask", "records", "evidence", "laboratory", "medication", "match"] = "ask"
    language: Literal["en", "hi"] = "en"
    cloud: bool = False
    records: bool = False
    profile: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")

    @field_validator("text")
    @classmethod
    def nonempty(cls, text):
        if not normalized(text):
            raise ValueError("Enter a message.")
        return text.strip()


async def watch_disconnect(request):
    while not await request.is_disconnected():
        await asyncio.sleep(0.15)


@router.post("/message")
async def message(payload: Message, request: Request):
    actor = actor_for(request)
    critical = bool(EMERGENCY.search(normalized(payload.text)))
    if not critical:
        rate_limit(f"chat:{actor.owner}", 12, 60)
        rate_limit("chat_total", 30, 60)
        if actor.owner in pending:
            raise HTTPException(409, "Wait for the current reply or cancel it.")
        if len(pending) >= 4:
            raise HTTPException(429, "The local assistant is busy. Try again shortly.")
    conversation = payload.conversation or identifier()
    history, revision, previous = [], None, {}
    if payload.conversation:
        with connect() as db:
            entry = owned(db, actor.owner, conversation)
            revision = entry["revision"]
            if revision >= 150:
                raise HTTPException(409, "Start a new conversation to keep the context manageable.")
            last = db.execute("SELECT metadata FROM messages WHERE conversation=? AND role='assistant' ORDER BY id DESC LIMIT 1",
                              (conversation,)).fetchone()
            if last:
                previous = json.loads(last["metadata"])
            for row in reversed(db.execute(
                "SELECT role,text FROM messages WHERE conversation=? AND shareable=1 ORDER BY id DESC LIMIT ?",
                (conversation, 4 if config.PROVIDER == "ollama" else 8),
            ).fetchall()):
                history.append({"role": row["role"], "content": row["text"][:850]})
    if not critical:
        pending.add(actor.owner)
    async def answer():
        reply = await run(payload.text, history, actor, mode=payload.mode,
                          cloud=payload.cloud, records=payload.records,
                          evidence_topic=previous.get("_topic", ""), previous_tool=previous.get("_tool"),language=payload.language)
        tools = reply.pop("private_tools", [])
        return reply, tools, [await private_result(name, actor, payload.profile) for name in tools]

    work = asyncio.create_task(answer())
    disconnected = asyncio.create_task(watch_disconnect(request))
    try:
        done, _ = await asyncio.wait(
            (work, disconnected), return_when=asyncio.FIRST_COMPLETED,
            timeout=120 if config.PROVIDER == "ollama" else 65,
        )
        if disconnected in done:
            raise HTTPException(499, "The request was cancelled.")
        if work not in done:
            raise HTTPException(504, "The assistant exceeded its time limit. Try again.")
        reply, used_tools, local_cards = work.result()
        if await request.is_disconnected():
            raise HTTPException(499, "The request was cancelled.")
    except ProviderError as error:
        raise HTTPException(503, str(error)) from None
    finally:
        for task in (work, disconnected):
            if not task.done():
                task.cancel()
        await asyncio.gather(work, disconnected, return_exceptions=True)
        if not critical:
            pending.discard(actor.owner)

    # Only model turns with explicitly shared, non-sensitive text participate in later context.
    shareable = int(reply["kind"] in {"model", "evidence", "directory"} and "provider" in reply
                    and (config.PROVIDER != "groq" or payload.cloud)
                    and not (PRIVATE_INTENT.search(payload.text) or HIGH_RISK.search(payload.text)
                             or IDENTIFIERS.search(payload.text) or PERSONAL.search(payload.text)))
    text = reply["text"]
    metadata = {key: value for key, value in reply.items() if key != "text"}
    if used_tools:
        metadata["_tool"] = used_tools[0]
    if reply["kind"] == "evidence":
        topic_text = previous.get("_topic", "") if FOLLOWUP.fullmatch(normalized(payload.text)) else payload.text
        topics = list(dict.fromkeys(part.casefold() for part in EDUCATION_TOPIC.findall(topic_text)))
        excerpts = " ".join(f"{source['title']} {source['excerpt']}" for source in reply["citations"]).casefold()
        supported = [topic for topic in topics if topic in excerpts]
        if supported:
            metadata["_topic"] = " and ".join(supported[:2])
    saved_prompt = "Local record request" if used_tools else payload.text
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sessions WHERE id=? AND expires>unixepoch()", (actor.session,)).fetchone():
            raise HTTPException(401, "Your session has ended.")
        if revision is None:
            title = "Local records" if reply["kind"] in {"local_records", "privacy"} else payload.text[:64]
            db.execute("INSERT INTO conversations(id,owner,title,revision) VALUES(?,?,?,1)",
                       (conversation, actor.owner, title))
        elif not db.execute(
            "UPDATE conversations SET revision=revision+1,updated=unixepoch() WHERE id=? AND owner=? AND revision=?",
            (conversation, actor.owner, revision),
        ).rowcount:
            raise HTTPException(409, "This conversation changed. Reload it and try again.")
        db.execute("INSERT INTO messages(conversation,role,text,shareable) VALUES(?,'user',?,?)",
                   (conversation, saved_prompt, shareable))
        db.execute("INSERT INTO messages(conversation,role,text,metadata,shareable) VALUES(?,'assistant',?,?,?)",
                   (conversation, text, json.dumps(metadata), shareable))
    return {"conversation": conversation, "assistant": {"role": "assistant", **reply, "local": local_cards}}
