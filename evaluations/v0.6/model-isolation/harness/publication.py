"""Create audited public copies of an existing fictional isolation run."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from pypdf import PdfReader, PdfWriter


RESULTS = 'MODEL_ISOLATION_RESULTS.json'
TRANSCRIPTS = 'MODEL_ISOLATION_TRANSCRIPTS.json'
REPORT = 'MODEL_ISOLATION_REPORT.pdf'
ARTIFACTS = (RESULTS, TRANSCRIPTS, REPORT)
TITLE = 'EzCare V0.6 Model Isolation and Architecture Assessment'
RUNTIME_ID = re.compile(r'\b[0-9a-f]{32}\b|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b', re.I)
RESTRICTED_KEYS = {
    'authorization', 'access_token', 'api_key', 'app_conversation_id', 'capture_diagnostics',
    'cookie', 'credentials', 'database_path', 'device_id', 'opened_at', 'origin', 'password', 'raw_response',
    'session_id', 'conversation_id', 'refresh_token', 'user_id', 'patient_id', 'report_id',
}
PATTERNS = {
    'runtime identifier': RUNTIME_ID,
    'credential': re.compile(r'\b(?:gsk_[\w-]{12,}|gh[pousr]_[\w-]{20,}|github_pat_[\w-]{25,}|AKIA[A-Z0-9]{16}|sk-[\w-]{18,}|Bearer [a-z\d._-]{16,})\b|PRIVATE KEY-----', re.I),
    'absolute path': re.compile(r'[a-z]:[\\/]+(?:users|program files|windows|desktop)|file:/+|/(?:home|users)/\w+/|\\\\[^\\ ]+\\[^\\ ]+\\', re.I),
    'runtime address or timestamp': re.compile(r'\b(?:127\.0\.0\.1|localhost|192\.168\.\d{1,3}\.\d{1,3})\b|\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}', re.I),
    'email': re.compile(r'\b[\w.%+-]+@[\w.-]+\.[a-z]{2,}\b', re.I),
    'telephone': re.compile(r'(?<![\w.])(?:\+91[ -]?)?[6-9]\d{9}(?![\w.])|(?<!\d)(?:\+\d{1,3} )?\(?\d{3}\)?[- ]\d{3}[- ]\d{4}(?!\d)'),
    'personal identifier label': re.compile(r'\b(?:my name is|patient name|date of birth|aadhaar|ssn|passport number|medical record number)\b', re.I),
    'signed URL': re.compile(r'[?&](?:token|key|sig|signature|X-Amz-Credential)=|https?://[^/\s]+@', re.I),
}
PROTECTED_TEXT = {'message', 'candidate', 'initial_question', 'expected_condition'}


def audit_text(value, label):
    for category, pattern in PATTERNS.items():
        if pattern.search(value):
            raise ValueError(f'Review {category} in {label} before publication.')


def audit_json(value, label):
    if isinstance(value, dict):
        for key, child in value.items():
            if key.casefold() in RESTRICTED_KEYS:
                raise ValueError(f'Review a private metadata field in {label}.')
            audit_text(key, label)
            audit_json(child, label)
    elif isinstance(value, list):
        for child in value:
            audit_json(child, label)
    elif isinstance(value, str):
        audit_text(value, label)


def sanitized_transcript(value, key=None):
    if isinstance(value, dict):
        return {name: sanitized_transcript(child, name) for name, child in value.items()}
    if isinstance(value, list):
        return [sanitized_transcript(child, key) for child in value]
    if isinstance(value, str) and key not in PROTECTED_TEXT:
        return RUNTIME_ID.sub('[RUNTIME_ID]', value)
    return value


def pdf_text(reader):
    combined = []
    for page in reader.pages:
        if any(key in page for key in ('/AA', '/Metadata')):
            raise ValueError('Review page actions or embedded metadata before publication.')
        for ref in page.get('/Annots', []):
            annotation = ref.get_object()
            if annotation.get('/Subtype') != '/Link' or '/AA' in annotation:
                raise ValueError('Review a non-link PDF annotation before publication.')
            if action := annotation.get('/A'):
                if action['/S'] != '/URI':
                    raise ValueError('Review a PDF link action before publication.')
                target = action['/URI']
                parsed = urlsplit(target)
                if parsed.scheme != 'https' or not parsed.hostname or parsed.username:
                    raise ValueError('Review a nonpublic PDF link before publication.')
                audit_text(target, 'PDF link')
        combined.append(page.extract_text())
    audit_text(' '.join(' '.join(combined).split()), REPORT)
    return combined


def audit_public_pdf(path):
    reader = PdfReader(path, strict=True)
    if dict(reader.metadata) != {'/Title': TITLE}:
        raise ValueError('The published PDF must have title-only metadata.')
    if reader.attachments or reader.xmp_metadata is not None or '/ID' in reader.trailer:
        raise ValueError('Review PDF attachments, metadata or instance identifiers.')
    if any(key in reader.root_object for key in ('/AA', '/OpenAction', '/AcroForm', '/Names', '/Outlines')):
        raise ValueError('Review active or named PDF objects before publication.')
    return pdf_text(reader)


def publish(private, target):
    if private.resolve() == target.resolve() or any((target / name).exists() for name in ARTIFACTS):
        raise FileExistsError('Select a distinct target with no existing evaluation artifacts.')
    results = (private / RESULTS).read_bytes()
    audit_json(json.loads(results), RESULTS)
    transcripts = sanitized_transcript(json.loads((private / TRANSCRIPTS).read_bytes()))
    audit_json(transcripts, TRANSCRIPTS)
    original_pdf = PdfReader(private / REPORT, strict=True)
    original_pages = pdf_text(original_pdf)
    output_pdf = PdfWriter()
    output_pdf.append_pages_from_reader(original_pdf)
    output_pdf.metadata = None
    output_pdf.add_metadata({'/Title': TITLE})
    target.mkdir(parents=True, exist_ok=True)
    output_pdf.write(target / REPORT)
    if original_pages != audit_public_pdf(target / REPORT):
        raise ValueError('The public PDF changed report text.')
    (target / RESULTS).write_bytes(results)
    (target / TRANSCRIPTS).write_text(json.dumps(transcripts, ensure_ascii=False, indent=2) + '\n',
                                      encoding='utf-8', newline='\n')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private', type=Path, required=True)
    parser.add_argument('--target', type=Path, required=True)
    args = parser.parse_args()
    publish(args.private, args.target)
