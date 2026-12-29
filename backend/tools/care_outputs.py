"""Structural output validation for the shared application handlers."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter


class View(BaseModel):
    model_config = ConfigDict(extra="allow")


class Identified(View):
    id: str


class Labelled(Identified):
    label: str


class Appointment(Identified):
    starts: int
    ends: int
    mode: Literal["in_person","phone","video"]


class ProviderStatus(View):
    provider: Literal["groq","ollama"]
    model: str
    configuration: str


class Case(Identified):
    profile: str
    doctor: str
    state: str
    scopes: list[str]


class Report(Labelled):
    pages: list[dict[str,JsonValue]]
    findings: list[dict[str,JsonValue]]
    corrections: dict[str,str]


class Workspace(View):
    role: Literal["patient","doctor"]
    visits: list[Appointment]


class Profile(View):
    profile: Identified
    chart: dict[str,JsonValue]


class Chart(View):
    name: str
    chart: dict[str,JsonValue]


class ProviderDirectory(Identified):
    name: str
    specialty: str
    reasons: list[str]


class Notification(Identified):
    body: str
    created: int
    read: int


class Draft(Identified):
    body: str
    state: str
    revision: int


class DraftRevision(View):
    id: int
    body: str
    state: str
    revision: int


class Operator(View):
    accounts: list[Identified]
    candidates: list[dict[str,JsonValue]]
    activity: list[dict[str,JsonValue]]


CLASSES = {
    "workspace":Workspace,"directory":list[ProviderDirectory],"cases":list[Case],"slots":list[Appointment],
    "own_slots":list[Appointment],"chart":Chart,"profile":Profile,"report_list":list[Labelled],
    "report":Report,"shared_report":Report,"comparison":dict[str,JsonValue],"timeline":list[Identified],"monitoring":dict[str,JsonValue],
    "guest_tracking":list[Identified],"notifications":list[Notification],"tasks":list[Identified],
    "recurrence":list[Identified],"notice_preferences":dict[str,JsonValue],"reminders":list[Identified],
    "drafts":list[Draft],"revisions":list[DraftRevision],"intake_questions":dict[str,JsonValue],
    "submission":dict[str,JsonValue],"operations":Operator,"credential":dict[str,JsonValue],"system":ProviderStatus,
    "account":dict[str,JsonValue],"display_name":dict[str,JsonValue] | None,
    "professional":dict[str,JsonValue],"edit_profile":None,"consent":None,"family":Identified,
    "caregiver":None,"measurement":Identified,"guest_measurement":Identified,"reminder":Identified,
    "pressure":dict[str,list[str]],"guest_pressure":dict[str,list[str]],
    "task":Identified,"stop_series":None,"set_preferences":None,"outcome":None,"intake":Identified,
    "intake_answer":dict[str,JsonValue],"handoff":None,"consult":Identified,"association":None,"sharing":None,
    "publish_slot":Identified,"book":Identified,"move":None,"cancel":None,"summary":Identified,
    "draft":Identified,"revise":None,"review":None,"acknowledge":None,"notice":None,
    "review_report":Report,"verify_professional":None,"account_state":None,
}
OUTPUTS = {tool:TypeAdapter(annotation or type(None)) for tool,annotation in CLASSES.items()}
