#!/usr/bin/env python3
"""Validate scoped source/report metadata on the trusted local review host."""
import hashlib
import json
import re
import subprocess
import sys
from release_evidence import VERSION, bindings, blob, candidate_scope, git, require, validate_review
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCLUDED = {'.git', '.local', 'target', '__pycache__', '.cargo-deny-advisory-dbs',
    '.agents', '.codex', 'AGENTS.md', 'AGENTS.override.md', 'README.internal.md'}

def source_digest(root=ROOT):
    digest = hashlib.sha256()
    for path in sorted(root.rglob('*')):
        rel = path.relative_to(root)
        if not path.is_file() or any(part in EXCLUDED for part in rel.parts):
            continue
        if rel.parts[:2] == ('security', 'pentest') or path.name == 'PENTEST.md':
            continue
        data = path.read_bytes()
        name = rel.as_posix().encode()
        digest.update(len(name).to_bytes(8, 'big') + name + len(data).to_bytes(8, 'big') + data)
    return digest.hexdigest()

def validate_report(content):
    errors = []
    if not re.search(r'^Status: PASS$', content, re.MULTILINE):
        errors.append('assessment must explicitly be PASS')
    for heading in ('Findings', 'Commands', 'Results', 'Remediation', 'Retest', 'Limitations'):
        if not re.search(r'^## ' + heading + r'\n\n\S', content, re.MULTILINE):
            errors.append('missing nonempty report section: ' + heading)
    for field in ('Reviewed commit', 'Source SHA256'):
        length = 40 if field == 'Reviewed commit' else 64
        if not re.search('^' + field + r': [0-9a-f]{' + str(length) + '}$', content, re.MULTILINE):
            errors.append('missing exact ' + field)
    if re.search(r'^Unresolved (?:critical|high): (?!0$)', content, re.MULTILINE):
        errors.append('unresolved critical/high finding')
    for severity in ('critical', 'high'):
        if f'Unresolved {severity}: 0' not in content:
            errors.append('missing zero unresolved ' + severity + ' finding count')
    return errors

def check(version, root=ROOT, *, describe=False):
    require(re.fullmatch(VERSION, version), 'Invalid release version')
    require(not git(root, 'status', '--porcelain') and not (root / 'PENTEST.md').exists(),
            'Clean candidate checkout required')
    head = git(root, 'rev-parse', 'HEAD').decode().strip()
    report = f'security/pentest/v{version}.md'
    if describe:
        scope = candidate_scope(root, head, version)
        tree, artifacts = bindings(root, head, scope)
        print('Reviewed commit:', head)
        print('Source SHA256:', tree)
        print('\n```toml', 'schema = 1', sep='\n')
        for field in ('assessor', 'reviewer'):
            print(field, '=', json.dumps(scope[field]))
        print('decision = "pending"\ndisposition = ""\n[targets]')
        for target in scope['targets']:
            print(target, '= ""')
        print('[artifacts]')
        for path, digest in artifacts.items():
            print(json.dumps(path), '=', json.dumps(digest))
        print('```')
        return
    content = blob(root, head, report, 65536).decode()
    errors = validate_report(content)
    require(not errors, ', '.join(errors))
    parents = git(root, 'show', '-s', '--format=%P', head).decode().split()
    require(len(parents) == 1, 'Expected one reviewed parent')
    candidate = parents[0]
    changes = git(root, 'diff-tree', '--no-renames', '--no-commit-id', '-r', '-z', '--name-only', candidate, head)
    require(changes == report.encode() + b'\0', 'Expected report-only commit')
    scope = candidate_scope(root, candidate, version)
    tree, artifacts = bindings(root, candidate, scope)
    validate_review(content, scope, candidate, tree, artifacts)
    blob(root, candidate, f'release-notes/v{version}.md', 65536)
    print('Local source/report metadata: PASS. Distribution requires separate trusted assessment.')


if __name__ == '__main__':
    args = sys.argv[1:]
    describe = args[:1] == ['--describe']
    if len(args) != 1 + describe:
        raise SystemExit('usage: check_release.py [--describe] X.Y.Z')
    try:
        check(args[-1], describe=describe)
    except (RuntimeError, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        reason = str(error) if type(error) is ValueError else 'invalid or unavailable release evidence'
        raise SystemExit('release blocked: ' + reason) from None
