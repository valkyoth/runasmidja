#!/usr/bin/env python3
"""Compare Rust delivery against independent scoped reads of disposable test values only."""
import os
import re
import tempfile
import ssl
import struct
import time
from build_identity import credential, identity_fixture
from process_limits import run_bounded
from qualify_sdk import PORT, handoff, OutcomeError, qualify as sdk
from smoke_probe import require
from stack_common import INSTANCE, STATE, NAMES, ROOT, BaoError, read_private
from stack_files import fixture_lock
from stack_resources import owned
from stack_smoke import require_denied
from stack_vault import timed_identity, read_version, KEYS, WORK_TTL

VERIFY = ROOT / 'hosted/target/debug/examples/verify_delivery'
DB, CACHE, BUILD = 1, 2, 3


def remaining(deadline):
    # The child has a relative timer. The supervisor separately enforces a
    # conservative absolute bound including startup, delivery, comparison and exit.
    left = min(10_000, (deadline - time.monotonic_ns()) // 1_000_000)
    require(left > 0, 'Grant expired')
    return left


def frame(anchor, grant, expected, purpose, *, request=None, workspace=1, version=1, window=10000):
    require(isinstance(expected, str) and re.fullmatch('[0-9a-f]{64}', expected),
            'Invalid test witness')
    header = struct.pack('>BBIII', purpose, purpose if request is None else request,
                         workspace, version, window)
    return header + expected.encode('ascii') + handoff(anchor, grant)


def verify(body, status, *, port=PORT, deadline=None):
    timeout = remaining(deadline) / 1000 if deadline is not None else 10
    result = run_bounded(str(VERIFY), str(port), data=body, allowed=(0, 1, 2, 3),
                         timeout=timeout, output_limit=1024, input_limit=12370, env={}, binary=True)
    require(not result.stdout and not result.stderr, 'Unexpected test output withheld')
    if deadline is not None:
        remaining(deadline)
    if result.returncode != status:
        raise OutcomeError(f'Delivery outcome {result.returncode} expected {status}')


def fault_cases():
    from sdk_kv_peer import cases
    from sdk_peer import certificate
    from pathlib import Path
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        context, anchor = certificate(Path(folder))
        cases(context, anchor, verify, frame)


def services(anchor):
    with timed_identity('runtime') as (grant, deadline):
        values = read_version('runtime', grant, KEYS[1:])
        db, cache = values['database_password'], values['valkey_password']
        verify(frame(anchor, grant, db, DB, window=remaining(deadline)), 0, deadline=deadline)
        verify(frame(anchor, grant, cache, CACHE, window=remaining(deadline)), 0, deadline=deadline)
        # Negative control proves that success means byte agreement, not merely a valid shape.
        verify(frame(anchor, grant, cache, DB, window=remaining(deadline)), 3, deadline=deadline)
        require_denied('runasmidja/data/work-registry', None, grant)
        verify(frame(anchor, grant, '0' * 64, BUILD, window=remaining(deadline)), 1, deadline=deadline)
    require_denied('runasmidja/data/runtime', None, grant)
    verify(frame(anchor, grant, db, DB), 1)


def registry(anchor):
    expired = False
    try:
        with timed_identity('developer') as (grant, deadline):
            value = credential('registry', grant)
            verify(frame(anchor, grant, value, BUILD, window=remaining(deadline)), 0, deadline=deadline)
            require_denied('runasmidja/data/runtime', None, grant)
            verify(frame(anchor, grant, '0' * 64, DB, window=remaining(deadline)), 1, deadline=deadline)
            # Deliberately pass an expired assertion with a fresh local window. Only a
            # real service denial qualifies. Cleanup of the expired grant can also deny.
            time.sleep(WORK_TTL + 1)
            require_denied('runasmidja/data/work-registry', None, grant)
            verify(frame(anchor, grant, value, BUILD), 1)
            expired = True
    except BaoError as error:
        if not expired or error.status != 403:
            raise
    require(expired, 'Missing expiration evidence')


def qualify():
    require(identity_fixture(INSTANCE) and 'SSLKEYLOGFILE' not in os.environ,
            'Use a private identity test instance with key logging disabled')
    sdk()
    with fixture_lock():
        info = owned('container', NAMES['openbao'], 'openbao')
        require(info and info['State']['Running'] and not (STATE / 'bootstrap.json').exists(),
                'Unexpected test vault state')
        anchor = ssl.PEM_cert_to_DER_cert(read_private(STATE / 'bao.crt'))
        fault_cases()
        print('Cross-workspace, purpose, version and budget denial before contact passed')
        services(anchor)
        print('Runtime field comparison, role isolation and revoked access passed')
        registry(anchor)
        print('Registry comparison, role isolation and real token expiry passed')


if __name__ == '__main__':
    try:
        qualify()
    except OutcomeError as error:
        raise SystemExit(str(error)) from None
    except Exception as error:
        raise SystemExit(f'Secret reference exercise failed ({type(error).__name__}), details withheld') from None
