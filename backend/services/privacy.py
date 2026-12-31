"""Server-owned request context for outbound calls, independent of redaction."""

from contextvars import ContextVar

from ezcare_gateway.privacy import detect, private_text

outbound = ContextVar("ezcare_outbound_check", default=None)
subject_names = ContextVar("ezcare_inference_subject_names", default=tuple)


def can_send():
    check = outbound.get()
    return check is None or bool(check())


def sensitive(text):
    return private_text(text) or bool(detect(text, names=subject_names.get()()))
