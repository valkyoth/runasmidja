#!/usr/bin/env python3
"""Exercise the private, bounded two-epoch vault rotation and recovery contract."""
import hmac
import os
import ssl
import time
from urllib.error import URLError

from audit_evidence import snapshot_audit
from qualification_openbao import audit_full
from qualify_secret_refs import BUILD, frame, verify, remaining
from qualify_sdk import OutcomeError
from rotation_fixture import (CONTROL, MANAGER, TTL, grant, active, read_slot, slot, rotation_fixture)
from rotation_lifecycle import policy, settled, promote, retire, renew, update
from smoke_probe import require
from stack_common import INSTANCE, STATE, NAMES, BaoError, bao, podman, read_private, wait_for
from stack_files import fixture_lock
from stack_resources import owned
from stack_smoke import require_denied
from stack_vault import bootstrap, identity


def reject(statuses, action):
    try:
        action()
    except BaoError as error:
        require(error.status in statuses, 'Unexpected service failure category')
        return
    raise RuntimeError('Required denial missing')


def owned_vault():
    info = owned('container', NAMES['openbao'], 'openbao')
    require(info and info['State']['Running'], 'Expected a running private vault')
    return info


def delivery(token, epoch, value, code=0, deadline=None):
    anchor = ssl.PEM_cert_to_DER_cert(read_private(STATE / 'bao.crt'))
    window = remaining(deadline) if deadline is not None else TTL * 1000
    payload = frame(anchor, token, value, epoch + 3, request=BUILD, version=epoch, window=window)
    verify(payload, code, deadline=deadline)


def reader_lifetime(epoch, expected):
    began = time.monotonic_ns()
    expired = False
    with grant(epoch) as (current, login):
        reject((400, 403), lambda: bao('auth/approle/login', login))
        require_denied('runasmidja/data/' + slot(3 - epoch), None, current)
        require_denied(CONTROL, {'data': {'epoch': '2'}}, current)
        require_denied('runasmidja/data/runtime', None, current)
        try:
            with grant(epoch) as (short, other_login):
                require(current != short and login != other_login, 'Role was not re-provisioned')
                delivery(short, epoch, expected)
                deadline = renew(current, epoch, began)
                time.sleep(TTL + 1)
                require_denied('runasmidja/data/' + slot(epoch), None, short)
                delivery(short, epoch, expected, 1)
                expired = True
        except BaoError as error:
            if not expired or error.status != 403:
                raise
        require(expired, 'Missing expiration proof')
        delivery(current, epoch, expected, deadline=deadline)
    require_denied('runasmidja/data/' + slot(epoch), None, current)
    reject((403,), lambda: bao('auth/token/renew-self', {'increment':'10s'}, current))
    delivery(current, epoch, expected, 1)
    print('Single-use AppRole, fresh replacement, renewal past initial TTL, expiry and revocation passed')


def promote_once():
    with identity(MANAGER) as manager:
        state = policy(manager)
        if state != ('1', 1):
            # Retry a pending write or assert that the completed epoch remains unchanged.
            return promote(manager)
        original = read_slot(1, manager)
        with grant(1) as (old, _):
            delivery(old, 1, original)
            replacement = promote(manager)
            # Old authority can read only the prior slot during this compatibility
            # window. It cannot deliver or complete current work under the new epoch.
            require(hmac.compare_digest(read_slot(1, old), original), 'Old read failed')
            require_denied('runasmidja/data/rotation/2', None, old)
            delivery(old, 1, original, 1)
            require(active(old) == 2, 'Reader failed to observe promotion')
        require_denied('runasmidja/data/rotation/1', None, old)
        reject((400,), lambda: update(manager))
        require(settled(manager) == 2, 'Stale write changed the policy')
        print('Candidate restore, rotation during work, stale reader and compare-and-set denial passed')
        return replacement


def restart(expected):
    info = owned_vault()
    captured = info['Id']
    snapshot_audit(info)
    podman('stop', captured)
    try:
        try:
            bao('sys/init')
        except URLError as error:
            require(isinstance(error.reason, ConnectionRefusedError), 'Expected offline endpoint')
        else:
            raise RuntimeError('Vault still reachable')
        delivery('offline-test-canary', 2, expected, 1)
    finally:
        require(owned('container', NAMES['openbao'], 'openbao')['Id'] == captured, 'Vault replaced')
        podman('start', captured)
        wait_for(lambda: bao('sys/init')['initialized'])
        try:
            require(bao('sys/seal-status')['sealed'] is True, 'Vault did not seal')
            reject((503,), lambda: bao(CONTROL, token='sealed-test-canary'))
            delivery('sealed-test-canary', 2, expected, 1)
        finally:
            require(bootstrap() is None, 'Unexpected bootstrap root')
    with identity(MANAGER) as manager:
        require(settled(manager) == 2 and hmac.compare_digest(read_slot(2, manager), expected),
                'Unexpected state after restart')
    with grant(2) as (fresh, _):
        delivery(fresh, 2, expected)
    print('Vault outage, seal, unseal, policy and SDK delivery after restart passed')


def audit_failure(expected):
    with grant(2) as (token, _):
        def blocked():
            reject((500, 503), lambda: read_slot(2, token))
            delivery(token, 2, expected, 1)
        audit_full(blocked)
        delivery(token, 2, expected)
    print('Rotation reader refuses unaudited acquisition and recovers after audit repair')


def qualify():
    require(rotation_fixture(INSTANCE) and 'SSLKEYLOGFILE' not in os.environ,
            'Private rotation instance required')
    with fixture_lock():
        owned_vault()
        from sdk_rotation_peer import check as policy_change
        policy_change(STATE)
        print('TLS peer policy changes before and during reads refused')
        require(not (STATE / 'bootstrap.json').exists(), 'Unexpected root custody')
        with identity(MANAGER) as manager:
            initial = policy(manager)
            require_denied('runasmidja/data/provisioning', None, manager)
            require_denied('runasmidja/data/runtime', None, manager)
        replacement = promote_once()
        restart(replacement)
        reader_lifetime(2, replacement)
        audit_failure(replacement)
        with identity(MANAGER) as manager:
            retire(manager, replacement)
            require(hmac.compare_digest(promote(manager), replacement), 'Retry changed credential')
        with grant(1) as (old, _):
            reject((404,), lambda: read_slot(1, old))
            delivery(old, 1, '0' * 64, 1)
        print('Old slot retired, no key destruction, repeat convergence passed',
              '(new)' if initial == ('1', 1) else '(resumed)')


if __name__ == '__main__':
    try:
        qualify()
    except OutcomeError as error:
        raise SystemExit(str(error)) from None
    except Exception as error:
        site = error.__traceback__
        while site.tb_next:
            site = site.tb_next
        # Public code location only. No exception text, URLs, paths or values.
        function = site.tb_frame.f_code.co_name
        raise SystemExit(f'Rotation failed ({type(error).__name__} at {function} line {site.tb_lineno}), details withheld') from None
