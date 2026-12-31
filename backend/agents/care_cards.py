"""Versioned UI primitives. This module never consumes model-generated markup."""
from typing import Literal

from pydantic import BaseModel, Field, JsonValue


class Option(BaseModel):
    value: str
    label: str


class FieldSpec(BaseModel):
    name: str
    label: str
    kind: Literal["text", "textarea", "select", "checkboxes", "number", "datetime"] = "text"
    initial: str | list[str] = ""
    options: list[Option] = Field(default_factory=list)
    required: bool = True


class Action(BaseModel):
    label: str
    intent: str
    params: dict[str, JsonValue] = Field(default_factory=dict)
    fields: list[FieldSpec] = Field(default_factory=list)
    tool: str | None = None
    confirm: bool = False


class Card(BaseModel):
    title: str
    type: Literal["card", "table", "trend", "form", "diagram"] = "card"
    text: str = ""
    columns: list[str] = Field(default_factory=list)
    rows: list[list[str | int | float | None]] = Field(default_factory=list)
    actions: list[Action] = Field(default_factory=list)
    href: str | None = None


def choice(value, label):
    return Option(value=str(value), label=str(label))


def field(name, label, kind="text", *, initial="", options=(), required=True):
    return FieldSpec(name=name, label=label, kind=kind, initial=initial, options=list(options), required=required)


def show(label, intent, **params):
    return Action(label=label, intent=intent, params=params)


def form(label, tool, fields=(), *, args=None, values=None):
    return Action(label=label, intent="prepare", tool=tool, params={"args": args or {}, "values": values or {}},
                  fields=list(fields))


def card(title, text="", *, actions=(), href=None):
    return Card(title=title, text=text, actions=list(actions), href=href)


def table(title, columns, rows, *, href=None):
    return Card(type="table", title=title, columns=list(columns), rows=list(rows)[:30], href=href)
