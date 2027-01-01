"""Short-lived, session-bound chat actions and durable at-most-once execution."""
import json
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..agents.care_cards import Action, Card, card
from ..agents.care_chat import render, text_card
from ..agents.clinical_safety import Urgency, assess, emergency_reply
from .record_access import validate as validate_record_access
from ..auth.session import get_actor
from ..database import connect, identifier
from ..tools.care_registry import authorize, execute, parse_body


class Interaction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    event: Literal["select", "confirm", "cancel"]
    values: dict[str, str | list[str]] = Field(default_factory=dict, max_length=150)
    language: Literal["en","hi","ta"] = "en"
    profile: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")


def expose_cards(db, actor, conversation, revision, reply):
    cards=[]
    for original in reply.get("cards",[])[:22]:
        data=Card.model_validate(original)
        shown=data.model_dump(mode="json",exclude={"actions"})
        shown["actions"]=[]
        for action in data.actions[:6]:
            key=identifier()
            grant=action.model_dump(mode="json")
            phase="confirm" if action.confirm else "select"
            db.execute("""INSERT INTO conversation_actions(id,conversation,session,revision,step,grant_json,expires)
                          VALUES(?,?,?,?,?,?,unixepoch()+900)""",(key,conversation,actor.session,revision,phase,json.dumps(grant)))
            shown["actions"].append({"id":key,"label":action.label,"fields":grant["fields"],"confirmation":action.confirm})
        cards.append(shown)
    return {**{key:value for key,value in reply.items() if not key.startswith("_") and key!="cards"},
            "card_version":1,"cards":cards}


def load_action(db, actor, conversation, key):
    row=db.execute("""SELECT a.*,c.revision AS latest FROM conversation_actions a
        JOIN conversations c ON c.id=a.conversation
        WHERE a.id=? AND a.conversation=? AND c.owner=? AND a.session=? AND a.expires>unixepoch()""",
        (key,conversation,actor.owner,actor.session)).fetchone()
    if not row:
        raise HTTPException(404,"This action expired or belongs to another conversation.")
    return row


def validate_fields(fields, values):
    valid={field.name:field for field in fields}
    if set(values)-set(valid):
        raise HTTPException(422,"One or more form fields are unexpected.")
    result={}
    for field in fields:
        value=values.get(field.name)
        if value is None or (value=="" and "." not in field.name):
            if field.required:
                raise HTTPException(422,f"Enter {field.label.lower()}.")
            continue
        opts={item.value for item in field.options}
        if isinstance(value,list):
            if field.kind!="checkboxes" or len(value)>len(opts) or not set(value)<=opts:
                raise HTTPException(422,"Choose only the offered values.")
        elif len(value)>2500 or field.kind=="checkboxes" or (field.kind=="select" and value not in opts):
            raise HTTPException(422,"Check the selected value.")
        result[field.name]=value
    return result


def check_current(row):
    if row["revision"]!=row["latest"]:
        raise HTTPException(409,"The conversation has moved on. Ask for the action again.")


def preview(tool, grant, fields, request):
    spec=authorize(tool,request)
    if not spec.write:
        raise HTTPException(422,"This tool cannot prepare a change.")
    args=grant.get("args",{})
    values={**grant.get("values",{}),**fields}
    if tool=="review_report":
        changes={key:value for key,value in fields.items()
                 if key!="manual_transcription" and value!=grant.get("initial_values",{}).get(key)}
        values={"corrections":{**grant.get("values",{}).get("corrections",{}),**changes},
                **({"manual_transcription":fields["manual_transcription"]} if "manual_transcription" in fields else {})}
    if spec.body and "confirmed" in spec.body.model_fields:
        values["confirmed"]=True
    values=parse_body(spec,values)
    labels=[]
    if grant.get("visit_label"):
        labels.append(grant["visit_label"])
    labels.extend(f"{name.replace('_',' ').title()}: {str(value)[:600]}" for name,value in values.items()
                  if name not in {"confirmed","profile","care","doctor","slot","corrections"} and value is not None)
    if tool=="review_report":
        labels.append("Save the reviewed transcription. Confirm you checked it against the original.")
    if tool=="book":
        labels.append("This reserves a slot inside EzCare.")
    if tool=="sharing":
        labels.append("This replaces the record categories shared with the doctor in this consultation.")
    action=Action(label="Confirm",intent="execute",tool=tool,confirm=True,params={"args":args,"values":values})
    return text_card("Review this change before confirming.",[card(spec.result,"\n".join(labels),actions=[action])])


def outcome_cards(tool, args, values, result):
    from ..agents.care_cards import show

    if tool in {"intake","intake_answer"}:
        entry=result.get("id") if tool=="intake" else args["entry"]
        return [card("Continue the intake",actions=[show("See follow-up questions","intake_questions",
                profile=args["profile"],entry=entry)],href="#symptoms")]
    if tool=="book":
        return [card("Appointment confirmation","Confirmation ID: "+result["id"],href="#appointments")]
    if tool=="consult":
        return [card("Consultation requested","Wait for the doctor to accept before booking.",href="#my-doctors")]
    if tool in {"draft","summary","revise","review"}:
        return [card("Clinical workspace",href="#clinical-drafts")]
    if tool in {"measurement","guest_measurement"}:
        return [card("Measurement recorded",str(values["value"])+" "+values["unit"],href="#tracking")]
    if tool in {"pressure","guest_pressure"}:
        return [card("Blood pressure recorded",values["systolic"]+"/"+values["diastolic"]+" mmHg",href="#tracking")]
    if tool=="outcome" and values["outcome"]=="worse":
        return [card("You reported feeling worse","Contact a qualified clinician. In an emergency in India, call 112.")]
    return []


async def interact(request, actor, conversation, payload):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row=load_action(db,actor,conversation,payload.id)
        if payload.event=="cancel":
            if row["state"]!="ready":
                raise HTTPException(409,"This action is already being processed or has ended.")
            db.execute("UPDATE conversation_actions SET state='cancelled',grant_json='{}' WHERE id=?",(payload.id,))
            return {"role":"assistant","text":"Action cancelled.","kind":"workspace","card_version":1,"cards":[]}
        if row["state"]=="done" and row["receipt"] and payload.event=="confirm":
            return json.loads(row["receipt"])
        if row["state"]!="ready":
            raise HTTPException(409,"This action was already used. Check the affected workspace before retrying.")
        check_current(row)
        if payload.event!=row["step"]:
            raise HTTPException(422,"Use the confirmation control displayed in this conversation.")
        action=Action.model_validate_json(row["grant_json"])
        revision=row["revision"]
        latest=db.execute("SELECT metadata FROM messages WHERE conversation=? AND role='assistant' ORDER BY id DESC LIMIT 1",
                          (conversation,)).fetchone()
        context_profile=json.loads(latest["metadata"]).get("_context",{}).get("profile") if latest else None
        if payload.event=="confirm":
            if payload.values:
                raise HTTPException(422,"A confirmation cannot change the reviewed values.")
            db.execute("UPDATE conversation_actions SET state='running' WHERE id=?",(payload.id,))

    if payload.event=="confirm":
        args=action.params.get("args",{})
        values=action.params.get("values",{})
        try:
            result=await execute(action.tool,request,args=args,values=values,confirmed=True)
            reply=text_card(authorize(action.tool,request).result+".",outcome_cards(action.tool,args,values,result))
        except HTTPException:
            with connect() as db:
                db.execute("UPDATE conversation_actions SET state='failed',grant_json='{}' WHERE id=?",(payload.id,))
            raise
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM conversations WHERE id=? AND owner=?",(conversation,actor.owner)).fetchone():
                raise HTTPException(409,"The action completed. Check the relevant workspace for its result.")
            response={"role":"assistant",**expose_cards(db,actor,conversation,revision,reply)}
            db.execute("UPDATE conversation_actions SET state='done',receipt=?,grant_json='{}' WHERE id=?",
                       (json.dumps({**response,"cards":[]}),payload.id))
        return response

    fields=validate_fields(action.fields,payload.values)
    clinical_text = ". ".join(str(value) for value in fields.values())
    if assess(clinical_text).urgency == Urgency.EMERGENCY:
        with connect() as db:
            db.execute("UPDATE conversation_actions SET state='cancelled',grant_json='{}' WHERE conversation=? AND session=? AND state='ready'",
                       (conversation,actor.session))
        return {"role": "assistant", "kind": "emergency", "text": emergency_reply(clinical_text, payload.language)["text"]}
    if action.tool:
        reply=preview(action.tool,action.params,fields,request)
    else:
        args={**action.params,**fields}
        chosen_profile=args.pop("profile",None) or payload.profile or context_profile
        if action.intent=="select_profile":
            args["profile"]=chosen_profile
        if action.intent=="intake_questions":
            args["profile"]=chosen_profile
        if action.intent in {"report", "report_view"}:
            args["language"]=payload.language
        reply=await render(action.intent,request,actor,chosen_profile,**args)
    if not get_actor(request):
        raise HTTPException(401,"Your session has ended.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        validate_record_access(db)
        building=load_action(db,actor,conversation,payload.id)
        check_current(building)
        if building["state"]!="ready":
            raise HTTPException(409,"This action has already ended.")
        # Each form can open a single confirmation. Choice and navigation actions
        # remain reusable because they only fetch current authorized information.
        if action.tool:
            db.execute("UPDATE conversation_actions SET state='done',grant_json='{}' WHERE id=?",(payload.id,))
        context=reply.get("_context")
        profile_changed = action.intent == "select_profile"
        if context:
            last=db.execute("SELECT id,metadata FROM messages WHERE conversation=? AND role='assistant' ORDER BY id DESC LIMIT 1",
                            (conversation,)).fetchone()
            if last:
                metadata=json.loads(last["metadata"])
                metadata["_context"] = context if profile_changed else {**metadata.get("_context", {}), **context}
                db.execute("UPDATE messages SET metadata=? WHERE id=?",(json.dumps(metadata),last["id"]))
        if profile_changed:
            revision += 1
            db.execute("UPDATE conversations SET revision=?,updated=unixepoch() WHERE id=?", (revision, conversation))
            reply["clear_workspace"] = True
        return {"role":"assistant",**expose_cards(db,actor,conversation,revision,reply)}
