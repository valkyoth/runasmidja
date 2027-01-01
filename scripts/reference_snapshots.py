"""Read factual metadata from two fixed, hash-bound upstream snapshots."""
import hashlib
import io
import json
import tarfile
import urllib.request
from pathlib import Path

from process_limits import run_bounded
from strict_json import parse_json

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.local/reference'
OUT = ROOT / 'docs/reference/catalogue'
MIB = 1024 * 1024
BASE, SELECTED = 'v11.5.0', 'v11.7.0'
TAGS = {
    BASE: ('58c1c599daa3c4ce3c6bff3aea4a47afb4e46040',
           '8cd426dd4f40f1423912d5fad91b578a86a65112',
           'd93fe0bf106edf6693ffb6253088fa1931cefdd776d534468a364e2b159b0266'),
    SELECTED: ('de20b73014936b8ce2c2f1f164e1450f4d11c15b',
               '2380912b8dc8bff57db7bee5826f03ce1ea9cbba',
               '886ee3d2a6882b9e8df48a078decc8f9123acb2ffee0aa813ad74c8e11d0e8b1'),
}
CATEGORIES = 'src/core/config/Categories.json'
OPERATIONS = 'src/core/operations/'
TESTS = 'tests/operations/tests/'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def archive(tag, fetch):
    _, commit, expected = TAGS[tag]
    location = CACHE / (commit + '.tar.gz')
    if not location.exists() and fetch:
        url = 'https://codeload.github.com/gchq/CyberChef/tar.gz/' + commit
        with urllib.request.urlopen(url, timeout=60) as response:
            if response.geturl() != url:
                raise ValueError('Unexpected archive redirect')
            raw = response.read(64 * MIB + 1)
        if len(raw) > 64 * MIB or digest(raw) != expected:
            raise ValueError('Archive identity changed')
        CACHE.mkdir(parents=True, mode=0o700, exist_ok=True)
        with location.open('xb') as target:
            target.write(raw)
    if location.is_symlink() or not location.is_file():
        raise ValueError('Missing fixed reference archive, use --fetch')
    with location.open('rb') as f:
        raw = f.read(64 * MIB + 1)
    if len(raw) > 64 * MIB or digest(raw) != expected:
        raise ValueError('Archive identity mismatch')
    return raw


def selected(path):
    return (path.startswith(('src/', 'tests/operations/', 'tests/browser/', 'tests/node/', 'tests/lib/'))
            or path in ('LICENSE', 'NOTICE', 'package.json', 'package-lock.json', 'CHANGELOG.md'))


def snapshot(raw, commit):
    """Call only after archive verification. No member is ever extracted to disk."""
    contents, hashes, seen = {}, {}, set()
    total = 0
    prefix = 'CyberChef-' + commit
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tree:
        for index, entry in enumerate(tree):
            parts = entry.name.split('/')
            if (index >= 2048 or parts[0] != prefix or entry.name in seen or
                    any(x in ('.', '..', '') for x in parts) or '\\' in entry.name or
                    any(ord(x) < 32 for x in entry.name)):
                raise ValueError('Unexpected reference path or file count')
            seen.add(entry.name)
            if entry.isdir():
                continue
            total += entry.size
            if (len(parts) < 2 or not entry.isfile() or not 0 <= entry.size <= 12 * MIB
                    or total > 64 * MIB):
                raise ValueError('Unexpected reference type or size')
            path = '/'.join(parts[1:])
            if not selected(path):
                continue
            source = tree.extractfile(entry).read(entry.size + 1)
            if len(source) != entry.size:
                raise ValueError('Truncated reference member')
            hashes[path] = digest(source)
            if ((path.startswith((OPERATIONS, 'src/core/lib/', TESTS)) and path.endswith('.mjs'))
                    or path in (CATEGORIES, 'src/node/config/excludedOperations.mjs', 'package.json')):
                if entry.size > MIB:
                    raise ValueError('Oversized parser input')
                contents[path] = source.decode('utf-8')
    return hashes, contents


def parse_source(contents):
    parser = ROOT / 'scripts/reference_ast.mjs'
    if not (ROOT / '.local/reference-driver/node_modules/acorn/dist/acorn.mjs').is_file():
        raise ValueError('Install the isolated reference parser per docs/reference/catalogue/README.md')
    result = run_bounded('node', '--max-old-space-size=256', parser,
                         data=json.dumps(contents).encode(), input_limit=16 * MIB,
                         output_limit=8 * MIB, timeout=45)
    return parse_json(result.stdout)


def capture(tag, fetch=False):
    tag_object, commit, sha = TAGS[tag]
    hashes, contents = snapshot(archive(tag, fetch), commit)
    package = parse_json(contents['package.json'])
    if (package['version'] != tag[1:] or package['license'] != 'Apache-2.0' or
            'LICENSE' not in hashes or OPERATIONS + 'index.mjs' in hashes):
        raise ValueError('Changed registry or unreviewed license')
    records = parse_source(contents)
    for group, prefix in [('ops', OPERATIONS), ('tests', TESTS)]:
        expected = {p for p in hashes if p.startswith(prefix) and p.endswith('.mjs')}
        if not expected or set(records[group]) != expected:
            raise ValueError('Unexpected source coverage')
    return dict(records, tag=tag, tag_object=tag_object, commit=commit, archive=sha,
                license=package['license'], hashes=hashes, categories=parse_json(contents[CATEGORIES]))
