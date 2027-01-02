#!/usr/bin/env python3
"""Prove offline lookup and decoding in the native tool and a sandboxed browser."""
import argparse
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from build_web import ROOT, assets
from serve_local import LocalServer


def install():
    folder = ROOT / '.local/browser-driver'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for manifest in ('package.json', 'package-lock.json'):
        shutil.copyfile(ROOT / 'tests/browser-driver' / manifest, folder / manifest)
    subprocess.run(['npm', '--prefix', folder, '--cache', ROOT / '.local/browser-cache',
                    'ci', '--ignore-scripts', '--no-audit', '--no-fund'], check=True, timeout=120)


def check_stalled_pipe(binary, *args):
    diagnostic = b'Recipe' if '--recipe' in args else b'Lookup' if args else b'Decoder'
    started = time.monotonic()
    with subprocess.Popen([binary, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as child:
        try:
            status = child.wait(timeout=6)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
        if (status != 1 or time.monotonic() - started < 1.9 or child.stdout.read() or
                child.stderr.read() != diagnostic + b' stopped or exceeded two seconds.\n'):
            raise RuntimeError('Invalid native supervision')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install-driver', action='store_true', help='install pinned test driver first')
    parser.add_argument('--browser', type=Path, help='path to Chrome or Chromium')
    args = parser.parse_args()
    browser = args.browser or shutil.which('google-chrome') or shutil.which('chromium')
    if not browser:
        parser.error('specify --browser /path/to/installed/browser')
    if args.install_driver:
        install()
    if not (ROOT / '.local/browser-driver/node_modules/playwright-core/index.mjs').exists():
        parser.error('run with --install-driver once to prepare the browser test driver')
    os.chdir(ROOT)
    subprocess.run(['node', '--test', *sorted(Path('tests/web').glob('*.test.mjs'))],
                   check=True, timeout=30)
    subprocess.run(['cargo', 'build', '--locked', '--offline', '--release', '--target-dir', 'target',
                    '-p', 'runasmidja-cli'], check=True, timeout=120)
    binary = ROOT / 'target/release/runasmidja-cli'
    check_stalled_pipe(binary)
    check_stalled_pipe(binary, '--find')
    check_stalled_pipe(binary, '--recipe', 'hex.encode@1')
    resources = assets()
    print('Local assets (bytes)', {key: len(value[1]) for key, value in resources.items()}, flush=True)
    with LocalServer(resources) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run(['node', 'tests/web/browser.mjs', browser, 'http://' + server.host + '/', binary],
                           check=True, timeout=120)
        finally:
            server.shutdown()
            thread.join(timeout=3)


if __name__ == '__main__':
    main()
