"""Assemble the fixed local-only assets in memory. No remote or runtime Wasm fetch."""
import base64
import json
import tempfile
from pathlib import Path

from build_catalogue import generated
from portable_link import WASM, link_wasm, tools
from process_limits import run_bounded

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'
EXPORTS = ('seed_push', 'seed_finish', 'seed_read', 'seed_find', 'linear_step', 'linear_finish')
STATIC = {'/': ('index.html', 'text/html'), '/app.mjs': ('app.mjs', 'text/javascript'),
          '/client.mjs': ('client.mjs', 'text/javascript'),
          '/transfer.mjs': ('transfer.mjs', 'text/javascript'),
          '/linear.mjs': ('linear.mjs', 'text/javascript'),
          '/operations.mjs': ('operations.mjs', 'text/javascript'),
          '/forms.mjs': ('forms.mjs', 'text/javascript'),
          '/protocol.mjs': ('protocol.mjs', 'text/javascript'),
          '/styles.css': ('styles.css', 'text/css'),
          '/sky.svg': ('sky.svg', 'image/svg+xml'), '/rune.svg': ('rune.svg', 'image/svg+xml')}


def read_asset(path, maximum):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Expected regular asset')
    with path.open('rb') as stream:
        data = stream.read(maximum + 1)
    if not 0 < len(data) <= maximum:
        raise ValueError('Invalid asset size')
    return data


def build_worker():
    directory = tools()
    with tempfile.TemporaryDirectory() as temp:
        target = Path(temp)
        run_bounded('cargo', 'rustc', '--locked', '--offline', '--release',
                    '--manifest-path', ROOT / 'Cargo.toml', '--target-dir', target,
                    '-p', 'runasmidja-browser', '--target', WASM, '--crate-type', 'staticlib',
                    '--', '-Clink-dead-code', '-Copt-level=s', '-Ccodegen-units=1')
        archive = target / WASM / 'release/librunasmidja_browser.a'
        wasm = target / 'decoder.wasm'
        names = link_wasm(directory, archive, EXPORTS, wasm)
        binary = read_asset(wasm, 64 * 1024)
    if not binary.startswith(b'\0asm\1\0\0\0'):
        raise ValueError('Unexpected Wasm header')
    data = base64.b64encode(binary).decode('ascii')
    header = f'const code = "{data}";\nconst names = {json.dumps(names)};\n'
    worker = header.encode() + read_asset(WEB / 'worker.mjs', 32 * 1024)
    if len(worker) > 128 * 1024 or len(worker.splitlines()) > 500:
        raise ValueError('Worker bundle exceeds limit')
    return worker


def assets():
    result = {url: (kind, read_asset(WEB / name, 64 * 1024))
              for url, (name, kind) in STATIC.items()}
    if result['/operations.mjs'][1] != generated()['web/operations.mjs'].encode():
        raise ValueError('Regenerate operation catalogue before building the worker')
    result['/worker.mjs'] = ('text/javascript', build_worker())
    return result
