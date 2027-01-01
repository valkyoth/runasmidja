#!/usr/bin/env python3
"""Exercise the hosted adapter with a real scoped grant and synthetic TLS fault cases."""
import os
import ssl
import tempfile
from pathlib import Path
from process_limits import run_bounded
from smoke_probe import require
from stack_common import ROOT, STATE, NAMES, BaoError, bao, read_private
from stack_files import fixture_lock
from stack_resources import owned
from stack_smoke import require_denied
from stack_vault import identity
from openbao_image import pins

BINARY = ROOT / 'hosted/target/debug/runasmidja-openbao'
PORT = 18200


class OutcomeError(RuntimeError):
    """Only numeric process outcomes may appear here."""


def handoff(anchor, token):
    require(isinstance(anchor, bytes) and 1 <= len(anchor) <= 8192, 'Invalid public anchor')
    require(isinstance(token, str) and 1 <= len(token) <= 4096
            and all('!' <= character <= '~' for character in token), 'Invalid handoff')
    return len(anchor).to_bytes(2) + anchor + len(token).to_bytes(2) + token.encode('ascii')


def child(body, expected, *, port=PORT, blocked=None):
    # No inherited environment or credential-bearing arguments. Exercise proxy isolation.
    env = {}
    if blocked:
        env[blocked] = 'http://127.0.0.1:1' if blocked != 'SSLKEYLOGFILE' else '/dev/null'
    result = run_bounded(str(BINARY), str(port), data=body, allowed=(0, 2, 3, 4, 5),
                         timeout=10, output_limit=1024, input_limit=12292, env=env, binary=True)
    require(not result.stdout and not result.stderr, 'Unexpected SDK child output withheld')
    if result.returncode != expected:
        raise OutcomeError(f'SDK outcome {result.returncode} expected {expected}')


def real_grant(anchor, unrelated):
    # identity() still performs the ordinary revoke in its finally block on *any* failure.
    # Only an already proven revocation may produce 403 from that final cleanup call.
    revoked = False
    try:
        with identity('runtime') as grant:
            child(handoff(unrelated, grant), 5)
            child(handoff(anchor, grant), 2, blocked='SSLKEYLOGFILE')
            child(handoff(anchor, grant), 0)
            require_denied('runasmidja/data/runtime', None, grant)
            child(handoff(anchor, grant), 4)
            revoked = True
    except BaoError as error:
        if not revoked or error.status != 403:
            raise
    require(revoked, 'SDK did not prove revocation')


def qualify():
    from sdk_peer import certificate, faults
    require('SSLKEYLOGFILE' not in os.environ, 'Disable TLS logging')
    with fixture_lock():
        info = owned('container', NAMES['openbao'], 'openbao')
        require(info and info['State']['Running'], 'Owned fixture unavailable')
        require(not (STATE / 'bootstrap.json').exists(), 'Unexpected bootstrap custody')
        health = bao('sys/health')
        require(health['version'] == pins()['version'] and health['initialized'] is True
                and health['sealed'] is False, 'Unexpected live server profile')
        anchor = ssl.PEM_cert_to_DER_cert(read_private(STATE / 'bao.crt'))
        with tempfile.TemporaryDirectory(dir=STATE) as folder:
            context, unrelated = certificate(Path(folder))
            real_grant(anchor, unrelated)
            print('OpenBao SDK exact TLS profile, wrong trust, key log refusal, self-revocation and reuse denial passed')
            faults(context, unrelated, child, handoff)
            print('Token-free health, changed version, response limits, redirects and error redaction passed')


if __name__ == '__main__':
    try:
        qualify()
    except OutcomeError as error:
        raise SystemExit(str(error)) from None
    except Exception as error:
        raise SystemExit(f'SDK qualification failed ({type(error).__name__}), details withheld') from None
