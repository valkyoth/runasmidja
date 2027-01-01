#!/usr/bin/env python3
"""Cargo v1 credential provider for the private synthetic read-only registry."""
import json
import stat
import signal
import sys
import os

from build_identity import identity_fixture, developer_registry
from stack_common import INSTANCE, checked_json

INDEX = 'sparse+https://registry.runasmidja.invalid/index/'


def respond(request):
    if (not isinstance(request, dict) or type(request.get('v')) is not int or request['v'] != 1
            or request.get('kind') != 'get' or request.get('operation') != 'read'
            or request.get('args', []) != []):
        return {'Err': {'kind': 'operation-not-supported'}}
    registry = request.get('registry')
    if not isinstance(registry, dict) or registry.get('index-url') != INDEX:
        return {'Err': {'kind': 'url-not-supported'}}
    return {'Ok': {'kind': 'get', 'token': developer_registry(), 'cache': 'never',
                   'operation_independent': False}}


def main():
    if (not identity_fixture(INSTANCE) or sys.argv[1:] != ['--cargo-plugin']
            or not all(stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in (0, 1))):
        raise SystemExit('Private fixture Cargo IPC required')
    signal.alarm(30)
    print('{"v":[1]}', flush=True)
    raw = sys.stdin.buffer.readline(8193)
    if len(raw) > 8192 or not raw.endswith(b'\n'):
        raise ValueError('Invalid Cargo request framing')
    print(json.dumps(respond(checked_json(raw))), flush=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, RecursionError):
        raise SystemExit('Cargo credential request failed; details withheld') from None
