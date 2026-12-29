"""Publish bounded workflow activities to the current chat response."""
from contextvars import ContextVar

sink = ContextVar("chat_progress_sink", default=None)


def activity(stage):
    publish = sink.get()
    if publish:
        publish(stage)
