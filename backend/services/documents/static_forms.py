"""Read safe, simple AcroForm values as literal text inside the OCR worker."""
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject

from .limits import DocumentError

ACTIVE = frozenset({"/OpenAction", "/AA", "/A", "/XFA", "/JS", "/Names", "/AF",
                    "/EF", "/Collection", "/RichMedia", "/CO"})
TYPES = frozenset({"/Tx", "/Btn", "/Ch"})


def checked(value):
    if not isinstance(value, DictionaryObject) or ACTIVE.intersection(value):
        raise DocumentError("pdf_active")
    return value


def literal(value):
    if isinstance(value, (TextStringObject, NameObject)):
        return " ".join(str(value).split())[:500]
    if isinstance(value, ArrayObject) and len(value) <= 12:
        return ", ".join(literal(item) for item in value)[:500]
    return ""


def widgets(reader):
    root = checked(reader.root_object)
    form = root.get("/AcroForm")
    allowed = {}
    pending = [(item, "", "") for item in children(checked(form.get_object()), "/Fields")] if form else []
    seen = set()
    while pending:
        ref, field_type, label = pending.pop()
        key = getattr(ref, "idnum", None)
        if key is None or key in seen or len(seen) >= 250 or len(pending) > 250:
            raise DocumentError("pdf_active")
        seen.add(key)
        field = checked(ref.get_object())
        field_type = field.get("/FT", field_type)
        if field_type and field_type not in TYPES:
            raise DocumentError("pdf_active")
        label = literal(field.get("/T")) or label
        value = literal(field.get("/V"))
        # Inherited parent values for widgets in a radio/select/text field.
        if not value and field.get("/Parent"):
            parent = checked(field["/Parent"])
            value = literal(parent.get("/V"))
        if field.get("/Subtype") == "/Widget":
            if not field_type:
                raise DocumentError("pdf_active")
            allowed[key] = f"{label or 'Form field'}: {value}" if value else ""
        pending.extend((item, field_type, label) for item in children(field, "/Kids"))
    pages = {}
    for index, page in enumerate(reader.pages, 1):
        checked(page)
        annotations = children(page, "/Annots")
        lines = []
        for item in annotations:
            widget = checked(item.get_object())
            key = getattr(item, "idnum", None)
            if widget.get("/Subtype") != "/Widget" or key not in allowed:
                raise DocumentError("pdf_active")
            if allowed[key]:
                lines.append(allowed[key])
        if lines:
            pages[index] = list(dict.fromkeys(lines))
    return pages


def children(obj, key):
    if key not in obj:
        return ()
    values = obj[key]
    if not isinstance(values, ArrayObject) or len(values) > 250:
        raise DocumentError("pdf_active")
    return values
