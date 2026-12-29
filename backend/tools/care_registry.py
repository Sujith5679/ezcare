"""Only these application handlers are callable by the conversational workspace."""
import asyncio
from dataclasses import dataclass
from inspect import Parameter, iscoroutinefunction, signature

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError, create_model
from pydantic.fields import FieldInfo

from ..api import accounts, admin, care, longitudinal, matching, reports, workspace
from ..auth.session import get_actor
from ..services.chat_progress import activity
from .care_outputs import OUTPUTS


@dataclass(frozen=True)
class Tool:
    handler: object
    roles: tuple[str, ...]
    result: str
    consent: str = "account"
    body: type[BaseModel] | None = None
    write: bool = False
    seconds: int = 12


PATIENT = ("patient",)
DOCTOR = ("doctor",)
STAFF = ("admin",)
CARE = PATIENT + DOCTOR
RECORDS = ("guest", "patient")
USERS = CARE + STAFF

TOOLS = {
    "workspace": Tool(workspace.overview, CARE, "Workspace overview"),
    "directory": Tool(matching.registered, ("guest",) + USERS, "Registered doctors"),
    "cases": Tool(care.list_care, CARE, "Consultations"),
    "slots": Tool(care.patient_slots, PATIENT, "In-app availability", "accepted case"),
    "own_slots": Tool(care.own_slots, DOCTOR, "Published availability"),
    "chart": Tool(care.chart, DOCTOR, "Shared chart", "accepted case and category"),
    "profile": Tool(workspace.read_profile, PATIENT, "Health profile", "profile consent"),
    "report_list": Tool(reports.reports, RECORDS, "Reports", "profile consent or guest session"),
    "report": Tool(reports.get_report, RECORDS, "Report extraction", "profile consent or guest session"),
    "shared_report": Tool(care.report_detail, DOCTOR, "Shared report extraction", "accepted case reports scope"),
    "comparison": Tool(care.compare_reports, DOCTOR, "Literal comparison", "accepted case reports scope"),
    "timeline": Tool(longitudinal.read_timeline, PATIENT, "Timeline", "profile consent"),
    "monitoring": Tool(longitudinal.care_timeline, DOCTOR, "Shared care timeline", "accepted case and category"),
    "guest_tracking": Tool(workspace.guest_measurements, ("guest",), "Temporary measurements", "guest session"),
    "notifications": Tool(workspace.notifications, USERS, "Notifications"),
    "tasks": Tool(longitudinal.tasks, PATIENT, "Care tasks", "owned profile consent"),
    "recurrence": Tool(longitudinal.recurring, PATIENT, "Recurring tasks", "owned profile consent"),
    "notice_preferences": Tool(longitudinal.schedule_preferences, PATIENT, "Notification preferences", "profile owner"),
    "reminders": Tool(workspace.reminders, PATIENT, "Reminders", "profile consent"),
    "drafts": Tool(care.drafts, CARE, "Drafts or released items", "case access and release status"),
    "revisions": Tool(care.clinical_history, DOCTOR, "Draft revisions", "accepted case"),
    "intake_questions": Tool(workspace.intake_support, PATIENT, "Intake questions", "profile consent", seconds=35),
    "submission": Tool(admin.submission, DOCTOR, "Credential submission"),
    "operations": Tool(admin.overview, STAFF, "Operational overview", "loopback admin"),
    "credential": Tool(admin.credential_review, STAFF, "Credential evidence", "loopback admin"),
    "system": Tool(admin.system, STAFF, "System status", "loopback admin"),
    "account": Tool(accounts.session, USERS, "Account settings"),
    "display_name": Tool(accounts.profile, USERS, "Display name saved", body=accounts.Profile, write=True),
    "professional": Tool(workspace.save_professional, DOCTOR, "Professional profile saved", body=workspace.Professional, write=True),
    "edit_profile": Tool(workspace.edit_profile, PATIENT, "Health profile saved", "profile write consent", workspace.HealthProfile, True),
    "consent": Tool(accounts.records_consent, PATIENT, "Record consent updated", body=accounts.Consent, write=True),
    "family": Tool(workspace.add_family, PATIENT, "Family profile created", "profile consent", workspace.HealthProfile, True),
    "caregiver": Tool(workspace.share_family, PATIENT, "Caregiver permissions updated", "profile owner", workspace.Caregiver, True),
    "measurement": Tool(workspace.track, PATIENT, "Measurement recorded", "profile write consent", workspace.Measurement, True),
    "guest_measurement": Tool(workspace.guest_measurement, ("guest",), "Temporary measurement recorded", "guest session", workspace.Measurement, True),
    "pressure": Tool(workspace.track_pressure, PATIENT, "Blood pressure recorded", "profile write consent", workspace.Pressure, True),
    "guest_pressure": Tool(workspace.guest_pressure, ("guest",), "Temporary blood pressure recorded", "guest session", workspace.Pressure, True),
    "reminder": Tool(workspace.new_reminder, PATIENT, "Reminder scheduled", "profile write consent", workspace.Reminder, True),
    "task": Tool(longitudinal.add_task, PATIENT, "Care task scheduled", "owned profile consent", longitudinal.Task, True),
    "stop_series": Tool(longitudinal.stop_series, PATIENT, "Recurring schedule stopped", "profile owner", workspace.Confirm, True),
    "set_preferences": Tool(longitudinal.set_schedule_preferences, PATIENT, "Notification preferences saved", "profile owner", longitudinal.SchedulePreferences, True),
    "outcome": Tool(longitudinal.report_outcome, PATIENT, "Care outcome recorded", "owned profile consent", longitudinal.Outcome, True),
    "intake": Tool(workspace.intake, PATIENT, "Symptom intake recorded", "profile write consent", workspace.Intake, True),
    "intake_answer": Tool(workspace.answer_intake, PATIENT, "Intake answer recorded", "profile write consent", workspace.IntakeAnswer, True),
    "handoff": Tool(workspace.handoff_intake, PATIENT, "Intake shared with your doctor", "accepted case intake scope", workspace.IntakeHandoff, True),
    "consult": Tool(care.request_care, PATIENT, "Consultation requested", "owned profile consent", care.Consultation, True),
    "association": Tool(care.association, CARE, "Consultation updated", "case participant", care.Association, True),
    "sharing": Tool(care.update_sharing, PATIENT, "Sharing updated", "accepted case owner", care.ScopeChange, True),
    "publish_slot": Tool(care.publish_slot, DOCTOR, "Availability published", "approved credentials", care.Slot, True),
    "book": Tool(care.book, PATIENT, "Appointment booked in EzCare", "accepted case owner", care.Booking, True),
    "move": Tool(care.move, PATIENT, "Appointment rescheduled", "accepted case owner", care.Move, True),
    "cancel": Tool(care.appointment_state, CARE, "Appointment cancelled", "case participant", workspace.Confirm, True),
    "summary": Tool(care.suggest_summary, DOCTOR, "Private chart draft saved", "accepted case and category", write=True, seconds=35),
    "draft": Tool(care.create_draft, DOCTOR, "Private draft saved", "accepted case", care.Draft, True),
    "revise": Tool(care.revise, DOCTOR, "Private draft revision saved", "accepted case and revision", care.Revision, True),
    "review": Tool(care.review_draft, DOCTOR, "Draft decision recorded", "accepted case and revision", care.Review, True),
    "acknowledge": Tool(care.acknowledge, PATIENT, "Acknowledgement recorded", "approved item owner", workspace.Confirm, True),
    "notice": Tool(workspace.read_notice, USERS, "Notification marked read", "recipient", write=True),
    "review_report": Tool(reports.review, RECORDS, "Report review saved", "profile write consent or guest session", reports.Review, True),
    "verify_professional": Tool(admin.decide, STAFF, "Credential review recorded", "loopback admin and revision", admin.Decision, True),
    "account_state": Tool(admin.account_state, STAFF, "Account status updated", "loopback admin", admin.AccountState, True),
}


def arguments_for(name, handler):
    fields = {}
    for key, param in signature(handler).parameters.items():
        if key in {"request", "payload"}:
            continue
        default = param.default
        if isinstance(default, FieldInfo):
            fields[key] = (param.annotation, default)
        else:
            fields[key] = (param.annotation, ... if default is Parameter.empty else default)
    return create_model(f"{name.title()}Args", __config__=ConfigDict(extra="forbid", strict=True), **fields)


ARGUMENTS = {name: arguments_for(name, tool.handler) for name, tool in TOOLS.items()}


def authorize(name, request):
    tool = TOOLS[name]
    actor = get_actor(request)
    if not actor:
        raise HTTPException(401, "Start a guest session or sign in.")
    if actor.role not in tool.roles:
        raise HTTPException(403, "This tool is unavailable for your account.")
    return tool


def parse_body(tool, values):
    if tool.body is None:
        return {}
    try:
        return tool.body.model_validate(values).model_dump(mode="json",exclude_unset=True)
    except ValidationError as error:
        fields = ", ".join(dict.fromkeys(str(item["loc"][0]) for item in error.errors() if item["loc"]))
        raise HTTPException(422, "Check the form fields" + (f" ({fields})." if fields else ".")) from None


async def execute(name, request, *, args=None, values=None, confirmed=False):
    tool = authorize(name, request)
    if tool.write and not confirmed:
        raise HTTPException(422, "Confirm this action before continuing.")
    try:
        params = ARGUMENTS[name].model_validate(args or {}).model_dump()
    except ValidationError:
        raise HTTPException(422, "Check the information supplied to this workspace action.") from None
    if tool.body:
        payload = dict(values or {})
        if "confirmed" in tool.body.model_fields:
            payload["confirmed"] = confirmed
        params["payload"] = tool.body.model_validate(parse_body(tool, payload))
    params["request"] = request
    activity("tools")
    job = tool.handler(**params) if iscoroutinefunction(tool.handler) else asyncio.to_thread(tool.handler, **params)
    if tool.write:
        # Keep the caller's task alive until the write outcome is known. It must
        # never be retried merely because the browser stops waiting for it.
        result = await job
    else:
        try:
            result = await asyncio.wait_for(job, timeout=tool.seconds)
        except TimeoutError:
            raise HTTPException(504, "The local tool timed out. Try again.") from None
    adapter = OUTPUTS[name]
    try:
        return adapter.dump_python(adapter.validate_python(result),mode="json")
    except ValidationError:
        raise HTTPException(502,"The workspace returned an unexpected result. Check the corresponding dashboard.") from None
