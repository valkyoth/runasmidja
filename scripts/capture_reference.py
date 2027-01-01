#!/usr/bin/env python3
"""Regenerate the reviewed factual index without running any CyberChef code."""
import argparse
import os
import shutil
import subprocess

from reference_catalogue import render
from reference_snapshots import BASE, SELECTED, OUT, ROOT, capture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check', action='store_true')
    modes.add_argument('--write', action='store_true')
    parser.add_argument('--fetch', action='store_true', help='fetch missing exact source archives')
    parser.add_argument('--install-parser', action='store_true', help='install isolated pinned Acorn only')
    options = parser.parse_args()
    os.chdir(ROOT)
    if options.install_parser:
        target = ROOT / '.local/reference-driver'
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        for file in ('package.json', 'package-lock.json'):
            shutil.copyfile(ROOT / 'tests/reference-driver' / file, target / file)
        subprocess.run(['npm', '--prefix', target, '--cache', ROOT / '.local/reference-cache',
                        'ci', '--ignore-scripts', '--no-fund', '--no-audit'], check=True, timeout=120)
    output = render(capture(BASE, options.fetch), capture(SELECTED, options.fetch))
    for name, blob in output.items():
        path = OUT / name
        if path.is_symlink() or len(blob) > 2 * 1024 * 1024:
            raise ValueError('Invalid reference record')
        if options.write:
            path.write_bytes(blob)
        elif path.read_bytes() != blob:
            raise ValueError('Reference capture differs from reviewed ' + name)
    print(f'{len(output)} capture files reproduced for {BASE} and {SELECTED}')


if __name__ == '__main__':
    main()
