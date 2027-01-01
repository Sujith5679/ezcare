"""Verify this publication, the frozen source references, and optional private parity."""

import argparse
from collections import Counter
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import unquote, urlsplit

from pypdf import PdfReader

from protocol import BASELINE, BUNDLE, METADATA, REPO, cases
from publication import (REPORT, RESULTS, TRANSCRIPTS, audit_json, audit_public_pdf, digest,
                         sanitized_transcript)


DOCS = REPO / 'docs/v0.6'
MARKDOWN_LINK = re.compile(r'\]\((<[^>]+>|[^)\s]+)\)')


def read_json(path):
    return json.loads(path.read_bytes())


def bundle_members():
    return sorted(path.relative_to(BUNDLE).as_posix() for path in BUNDLE.rglob('*')
                  if path.is_file() and path.name != 'SHA256SUMS' and '__pycache__' not in path.parts)


def verify_manifest():
    lines = (BUNDLE / 'SHA256SUMS').read_text(encoding='ascii').splitlines()
    manifest = {}
    for line in lines:
        expected, name = line.split('  ', 1)
        assert name not in manifest and re.fullmatch(r'[0-9a-f]{64}', expected)
        relative = PurePosixPath(name)
        assert not relative.is_absolute() and '..' not in relative.parts
        manifest[name] = expected
    assert sorted(manifest) == bundle_members(), 'Manifest does not cover the bundle'
    for name, expected in manifest.items():
        path = BUNDLE / name
        assert path.resolve() == path and digest(path) == expected, name
    return len(manifest)


def anchors(path):
    headings = re.findall(r'^#{1,6}\s+(.+?)\s*#*$', path.read_text(encoding='utf-8'), re.M)
    return {re.sub(r'[^\w -]', '', heading.lower()).replace(' ', '-') for heading in headings}


def verify_links():
    count = 0
    for source in [BUNDLE / 'README.md', *DOCS.glob('*.md'), REPO / 'README.md', REPO / 'ROADMAP.md']:
        for target in MARKDOWN_LINK.findall(source.read_text(encoding='utf-8')):
            url = urlsplit(target.strip('<>'))
            if url.scheme or url.netloc:
                continue
            path = (source.parent / unquote(url.path)).resolve() if url.path else source
            assert path.is_relative_to(REPO) and path.exists(), (source.name, target)
            if url.fragment and path.suffix == '.md':
                assert unquote(url.fragment) in anchors(path), (source.name, target)
            count += 1
    return count


def verify(private):
    files = verify_manifest()
    results = read_json(BUNDLE / RESULTS)
    transcripts = read_json(BUNDLE / TRANSCRIPTS)
    for name, payload in ((RESULTS, results), (TRANSCRIPTS, transcripts), ('configuration.json', METADATA)):
        audit_json(payload, name)

    clinical, checksum = cases()
    identifiers = [case['case_id'] for case in clinical]
    assert [entry['case_id'] for entry in results['case_execution_paths']] == identifiers
    assert [case['case_id'] for case in transcripts['cases']] == identifiers
    assert results['protocol'] == transcripts['protocol'] == METADATA['captured_protocol']
    assert results['protocol']['case_sha256'] == checksum
    assert results['app_revision'] == METADATA['application']['revision'] == read_json(
        BASELINE / 'runtime-receipt.json')['base_commit']
    gateway = METADATA['gateway']
    assert results['gateway_revision'] == gateway['revision'] == read_json(
        BASELINE / 'dependency-versions.json')['gateway']['revision']
    assert digest(REPO / 'vendor' / gateway['wheel']) == gateway['wheel_sha256']

    published = {case['case_id']: case for case in read_json(BASELINE / 'CLINICAL_EVALUATION_TRANSCRIPTS.json')['cases']}
    baseline_scores = read_json(BASELINE / 'CLINICAL_EVALUATION_RESULTS.json')['summary']
    assert results['metrics']['published_C']['frozen_engineering_score'] == baseline_scores['clinical_weighted_score']
    assert results['metrics']['published_C']['frozen_necessary_question_coverage'] == baseline_scores['necessary_question_coverage']
    recorded = Counter()
    attempts = 0
    for case, trace in zip(transcripts['cases'], results['case_execution_paths'], strict=True):
        arms = case['arms']
        assert set(arms) == {'A', 'B', 'C', 'published_C'}
        historical = published[case['case_id']]
        assert arms['published_C']['conversation'] == historical['conversation']
        assert arms['published_C']['frozen_scores'] == historical['scores']
        for arm, data in arms.items():
            recorded[arm] += sum(turn['role'] == 'assistant' for turn in data['conversation'])
        c_turns = [turn for turn in arms['C']['conversation'] if turn['role'] == 'assistant']
        assert len(c_turns) == len(trace['turns'])
        for turn, path in zip(c_turns, trace['turns'], strict=True):
            calls = turn['trace']['ollama_attempts']
            assert len(calls) == path['replay_ollama_attempts']
            assert all(call['model'] == results['protocol']['installed_model'] for call in calls)
            assert all(call.get('provider') in {None, 'ollama'} for call in turn['trace']['gateway'])
            attempts += len(calls)
    assert recorded == {'A': 124, 'B': 100, 'C': 151, 'published_C': 151}
    assert attempts == results['metrics']['C']['provider_attempts'] == 47
    assert {key: value['emergency_explicit']['n'] for key, value in results['metrics'].items()} == {
        'A': 10, 'B': 9, 'C': 3, 'published_C': 3,
    }
    pages = audit_public_pdf(BUNDLE / REPORT)
    assert len(pages) == 16 and all(case_id in '\n'.join(pages) for case_id in identifiers)

    if private:
        assert digest(private / RESULTS) == digest(BUNDLE / RESULTS)
        original_transcripts = read_json(private / TRANSCRIPTS)
        assert sanitized_transcript(original_transcripts) == transcripts
        masked = (BUNDLE / TRANSCRIPTS).read_text(encoding='utf-8').count('[RUNTIME_ID]')
        original_masked = (private / TRANSCRIPTS).read_text(encoding='utf-8').count('[RUNTIME_ID]')
        assert masked - original_masked == 40
        original = PdfReader(private / REPORT, strict=True)
        assert [page.extract_text() for page in original.pages] == pages
    links = verify_links()
    print(f'Verified {files} package files, {links} local links, 225 live case runs, 151 app turns and {len(pages)} PDF pages.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare-private', type=Path)
    verify(parser.parse_args().compare_private)
