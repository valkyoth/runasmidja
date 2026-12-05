#!/usr/bin/env python3
"""Exercise real private build grants with synthetic signed GitHub-shaped assertions."""
import base64
import json
import os
import tempfile
from pathlib import Path
import time
from contextlib import contextmanager

from build_identity import FIXTURE_INSTANCE, FIXTURE_ISSUER, PURPOSES, TTL, credential, developer_registry, role, sign, workload
from stack_common import INSTANCE, STATE, ROOT, NAMES, BaoError, bao, read_private, podman, wait_for
from stack_files import fixture_lock
from stack_vault import identity
from smoke_probe import require


def segment(data):
    raw = json.dumps(data, separators=(',', ':')).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip('=')


def assertion(purpose, **overrides):
    spec = role(purpose)
    now = int(time.time())
    claims = {**spec['bound_claims'], 'iss': FIXTURE_ISSUER, 'sub': spec['bound_subject'],
              'aud': spec['bound_audiences'][0], 'iat': now, 'nbf': now - 1, 'exp': now + 60,
              **overrides}
    message = segment({'typ': 'JWT', 'alg': 'RS256'}) + '.' + segment(claims)
    with identity('fixture-issuer') as token:
        result = bao('transit/sign/fixture-issuer', {'input': base64.b64encode(message.encode()).decode(),
            'hash_algorithm': 'sha2-256', 'signature_algorithm': 'pkcs1v15'}, token)
    signature = result['data']['signature'].split(':')[2]
    return message + '.' + base64.urlsafe_b64encode(base64.b64decode(signature, validate=True)).decode().rstrip('=')


@contextmanager
def rejected(*statuses):
    try:
        yield
    except BaoError as error:
        if error.status not in statuses:
            raise RuntimeError('Unexpected denial status') from None
    else:
        raise RuntimeError('Expected operation to be denied')


def auth_denials():
    for field in ('repository', 'repository_id', 'repository_owner_id', 'ref', 'ref_type',
                  'environment', 'workflow_ref', 'iss', 'aud', 'sub'):
        with rejected(400, 403), workload('registry', assertion('registry', **{field: 'wrong'}), fixture=True):
            pass
    for event in ('pull_request', 'pull_request_target'):
        with rejected(400, 403), workload('registry', assertion('registry', event_name=event), fixture=True):
            pass
    with rejected(400, 403), workload('registry', assertion('registry', exp=int(time.time()) - 120), fixture=True):
        pass
    parts = assertion('registry').split('.')
    parts[-1] = ('A' if parts[-1][0] != 'A' else 'B') + parts[-1][1:]
    with rejected(400, 403), workload('registry', '.'.join(parts), fixture=True):
        pass


def cargo_handoff(expected):
    from cargo_registry_credential import INDEX
    from process_limits import run_bounded
    request = {'v': 1, 'kind': 'get', 'operation': 'read', 'registry': {'index-url': INDEX}}
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        env = {'PATH': os.defpath, 'RUNASMIDJA_STACK_ID': FIXTURE_INSTANCE,
               'PYTHONDONTWRITEBYTECODE': '1', 'HOME': folder, 'CARGO_HOME': folder,
               'CARGO_TARGET_DIR': str(Path(folder) / 'target')}
        result = run_bounded(str(ROOT / 'scripts/cargo_registry_credential.py'), '--cargo-plugin',
                             data=json.dumps(request) + '\n', output_limit=8192, timeout=15, env=env)
        require(not any(Path(folder).iterdir()), 'Credential provider wrote to private tool storage')
    hello, response = map(json.loads, result.stdout.splitlines())
    require(not result.stderr and hello == {'v': [1]} and response == {
        'Ok': {'kind': 'get', 'token': expected, 'cache': 'never', 'operation_independent': False}},
        'Cargo read-only credential handoff failed')


def unavailable_and_sealed():
    from stack_resources import owned
    from stack_vault import bootstrap
    from audit_evidence import snapshot_audit
    from urllib.error import URLError
    jwt = assertion('deploy')
    name = NAMES['openbao']
    info = owned('container', name, 'openbao')
    container = info['Id']
    snapshot_audit(info)
    podman('stop', container)
    try:
        try:
            with workload('deploy', jwt, fixture=True):
                raise RuntimeError('Stopped vault issued a grant')
        except URLError as error:
            require(isinstance(error.reason, ConnectionRefusedError), 'Expected stopped endpoint')
    finally:
        require(owned('container', name, 'openbao')['Id'] == container, 'Vault restart identity drift')
        podman('start', container)
        wait_for(lambda: bao('sys/init')['initialized'])
        try:
            require(bao('sys/seal-status')['sealed'], 'Expected sealed vault')
            with rejected(503), workload('deploy', jwt, fixture=True):
                pass
            with rejected(503):
                developer_registry()
        finally:
            require(bootstrap() is None, 'Unexpected bootstrap root')
    with workload('deploy', assertion('deploy'), fixture=True) as token:
        credential('deploy', token)


def qualify():
    if INSTANCE != FIXTURE_INSTANCE or (STATE / 'bootstrap.json').exists():
        raise RuntimeError('A root-revoked identity fixture is required')
    auth_denials()
    values = {}
    payload = b'Runasmidja disposable release qualification'
    for purpose in PURPOSES:
        with workload(purpose, assertion(purpose), fixture=True) as token:
            for other in PURPOSES:
                if other == purpose:
                    continue
                with rejected(403):
                    if other == 'sign':
                        sign(payload, token)
                    else:
                        credential(other, token)
            if purpose == 'sign':
                signature = sign(payload, token)
                with identity('fixture-issuer') as verifier:
                    for data, valid in ((payload, True), (payload + b'x', False)):
                        checked = bao('transit/verify/release', {
                            'input': base64.b64encode(data).decode(), 'signature': signature}, verifier)
                        require(checked['data']['valid'] is valid, 'Release signature verification failed')
                with rejected(403):
                    bao('transit/export/signing-key/release', token=token)
            else:
                values[purpose] = credential(purpose, token)
        with rejected(403):
            if purpose == 'sign':
                sign(payload, token)
            else:
                credential(purpose, token)
    require(len(set(values.values())) == 3 and developer_registry() == values['registry'],
            'Synthetic build credential isolation failed')
    cargo_handoff(values['registry'])
    unavailable_and_sealed()
    with identity('developer') as token:
        with rejected(403):
            credential('publish', token)
    jwt = assertion('registry')
    expired = bao('auth/fixture-actions/login', {'role': 'registry', 'jwt': jwt})['auth']
    require(expired['lease_duration'] <= TTL, 'Unexpected test grant lifetime')
    time.sleep(TTL + 1)
    with rejected(403):
        credential('registry', expired['client_token'])
    with workload('registry', assertion('registry'), fixture=True) as replacement:
        require(credential('registry', replacement) == values['registry'], 'Reauthentication changed credential')
    values.update(assertion=jwt, expired=expired['client_token'], revoked=replacement)
    from stack_qualification import leakage
    for name in ('developer', 'fixture-issuer'):
        values[name] = json.loads(read_private(STATE / (name + '-role.json')))['secret_id']
    leakage(values)
    print('Real JWT signature/claims, four purpose policies, Transit signing, expiry, revocation and reacquisition: PASS')


if __name__ == '__main__':
    try:
        with fixture_lock():
            qualify()
    except (RuntimeError, ValueError, KeyError, OSError):
        raise SystemExit('Build identity qualification failed; private diagnostics withheld') from None
