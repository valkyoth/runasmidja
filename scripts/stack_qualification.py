#!/usr/bin/env python3
"""Actual-service qualification; preserves all fixture data and reports no secrets."""
import json
import ssl
from pathlib import Path
import uuid
import urllib.error
from unittest.mock import patch
from stack_common import STATE, NAMES, BaoError, bao, podman, read_private, replace_private, read_owned_regular_bounded
from stack_resources import owned, stop, UnownedFixture
from qualification_container import temporary_container, LABEL
import stack_resources
from stack_vault import provisioning_values, runtime_values
import stack
import stack_common
from audit_evidence import snapshot_audit, audit_text
from stack_files import fixture_lock
from stack_smoke import smoke


def require(value, message):
    if not value:
        raise RuntimeError(message)


def no_consumers_running():
    for service in ('postgres', 'valkey'):
        info = owned('container', NAMES[service], service)
        require(not info or not info['State']['Running'], 'Dependent startup escaped vault failure')


def bad_ca():
    system_trust = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    system_trust.load_default_certs()
    with patch.object(stack_common, 'vault_tls', return_value=system_trust):
        try:
            provisioning_values()
        except urllib.error.URLError as error:
            require(isinstance(error.reason, ssl.SSLCertVerificationError), 'Bad-CA test did not fail certificate verification')
        else:
            raise RuntimeError('Wrong vault CA accepted')


def cold_start():
    start = stack.start_container
    def interrupted(service, image, args):
        if service == 'postgres':
            raise RuntimeError('Injected interruption after vault issuance')
        return start(service, image, args)
    with patch.object(stack, 'start_container', side_effect=interrupted):
        try:
            stack.up()
        except RuntimeError as error:
            require(str(error) == 'Injected interruption after vault issuance', 'Unexpected startup failure')
        else:
            raise RuntimeError('Fault injection did not interrupt startup')
    no_consumers_running()
    bad_ca()
    no_consumers_running()
    values = provisioning_values()
    root = json.loads(read_private(STATE / 'bootstrap.json'))['root_token']
    bao('sys/seal', {}, root)
    try:
        provisioning_values()
    except BaoError as error:
        require(error.status == 503, 'Unexpected sealed-vault response')
    else:
        raise RuntimeError('Sealed vault issued credentials')
    no_consumers_running()
    recovery = json.loads(read_private(STATE / 'recovery.json'))['keys_base64'][0]
    bao('sys/unseal', {'key': recovery})
    from time import sleep
    # OpenBao issues a separate short-lived restart credential. Keep the
    # ordinary scoped identity and its lifetime intact.
    short = bao('auth/approle/role/runasmidja-provision/secret-id', {'ttl': '1s'}, root)['data']
    login = json.loads(read_private(STATE / 'provision-role.json'))
    login['secret_id'] = short['secret_id']
    sleep(1.2)
    try:
        bao('auth/approle/login', login)
    except BaoError as error:
        require(error.status in (400, 403), 'Unexpected expired grant response')
    else:
        raise RuntimeError('Expired restart grant accepted')
    cert = STATE / 'bao.crt'
    cert.rename(STATE / 'missing-ca-test.crt')
    try:
        try:
            provisioning_values()
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError('Missing TLS trust accepted')
    finally:
        (STATE / 'missing-ca-test.crt').rename(cert)
    no_consumers_running()
    original = read_private(STATE / 'provision-role.json')
    bad = json.loads(original)
    bad['secret_id'] = str(uuid.uuid4())
    replace_private(STATE / 'provision-role.json', json.dumps(bad))
    try:
        try:
            stack.up()
        except BaoError as error:
            require(error.status in (400, 403), 'Unexpected identity-denial response')
        else:
            raise RuntimeError('Denied provisioning identity started consumers')
        no_consumers_running()
    finally:
        replace_private(STATE / 'provision-role.json', original)
    stack.up()
    require(provisioning_values() == values, 'Partial retry replaced issued credentials')
    require(not (STATE / 'bootstrap.json').exists(), 'Bootstrap custody was not removed')
    try:
        bao('auth/token/lookup-self', token=root)
    except BaoError as error:
        require(error.status == 403, 'Unexpected revoked-root response')
    else:
        raise RuntimeError('Root remains usable')
    print('Empty-state vault issuance, interrupted retry, seal/identity denials, root revocation: PASS')
    return root


def leakage(values, bootstrap_root=None):
    needles = list(values.values())
    if bootstrap_root:
        needles.append(bootstrap_root)
    for role in ('provision', 'runtime'):
        needles.append(json.loads(read_private(STATE / (role + '-role.json')))['secret_id'])
    needles += json.loads(read_private(STATE / 'recovery.json'))['keys_base64']
    needles.append(read_private(STATE / 'bao.key').splitlines()[1])
    for service, name in NAMES.items():
        info = owned('container', name, service)
        require(info, 'Owned service missing')
        container = info['Id']
        pid = info['State']['Pid']
        require(type(pid) is int and pid > 0, 'Invalid service PID')
        with (Path('/proc') / str(pid) / 'environ').open('rb') as stream:
            environment = stream.read(65537)
        current = owned('container', name, service)
        require(current and current['Id'] == container and current['State']['Pid'] == pid,
                'Service identity changed during environment check')
        require(0 < len(environment) <= 65536 and environment.endswith(b'\0'),
                'Service environment incomplete or oversized')
        require(not any(value.encode() in environment for value in needles),
                'Secret found in service environment')
        for args in (('inspect', container), ('logs', '--tail', '2000', container)):
            result = podman(*args, output_limit=1024 * 1024, timeout=30)
            text = result.stdout + result.stderr
            require(not any(value in text for value in needles), 'Secret found in container metadata/logs')
    snapshot_audit(owned('container', NAMES['openbao'], 'openbao'))
    audit = audit_text()
    require(not any(value in audit for value in needles), 'Secret found in audit log')
    require('runasmidja/data/' in audit, 'Required read audit evidence missing')
    if bootstrap_root:
        require('random' in audit, 'Required issuance audit evidence missing')
    print('Credential/recovery/TLS disclosure scan of process environments, container metadata/logs and vault audit: PASS')


def require_collision(check):
    try:
        check()
    except UnownedFixture:
        return
    raise RuntimeError('Expected an ownership denial')


def collisions():
    # The temporary resources intentionally lack the normal fixture labels.
    owner = str(uuid.uuid4())
    name = 'runasmidja-qualification-' + owner
    image = stack.fixture_images()['postgres']
    made = []
    try:
        for kind in ('network', 'volume'):
            podman(kind, 'create', '--label', LABEL + '=' + owner, name)
            made.append(kind)
            require_collision(lambda: owned(kind, name, 'postgres'))
        with temporary_container(name, owner, image, ['--network', 'none', '--read-only', '--cap-drop', 'ALL']):
            require_collision(lambda: owned('container', name, 'postgres'))
            with patch.dict(stack_resources.NAMES, {'postgres': name}):
                require_collision(stop)
    finally:
        for kind in reversed(made):
            info = json.loads(podman(kind, 'inspect', name).stdout)[0]
            labels = info['labels'] if kind == 'network' else info['Labels']
            require(labels.get(LABEL) == owner, 'Qualification cleanup ownership changed')
            podman(kind, 'rm', name)
    print('Real wrong-label container/network/volume and stop denials: PASS')


def running_ids():
    result = {}
    for service, name in NAMES.items():
        info = owned('container', name, service)
        require(info and info['State']['Running'] is True, 'Missing running service')
        pid = info['State']['Pid']
        require(type(pid) is int and pid > 0, 'Invalid running process')
        result[service] = (info['Id'], pid, info['State']['StartedAt'])
    return result


def repeat_start():
    before = running_ids()
    credentials = provisioning_values()
    stack.up()
    require(running_ids() == before, 'Second startup replaced a running service')
    require(provisioning_values() == credentials, 'Second startup changed credentials')
    print('Repeated startup retained inspected container IDs, PIDs, start times and credentials: PASS')


def qualify():
    from stack_common import require_rootless
    require_rootless()
    bootstrap_root = None
    if not (STATE / 'provision-role.json').exists():
        bootstrap_root = cold_start()
    else:
        print('Retained fixture: initial empty-state test belongs to the first qualification run.')
        stack.up()
    repeat_start()
    smoke()
    if bootstrap_root:
        leakage(provisioning_values(), bootstrap_root)
    bad_ca()
    values = provisioning_values()
    require(runtime_values() == {k: values[k] for k in ('database_password', 'valkey_password')}, 'Runtime projection mismatch')
    podman('exec', '-i', owned('container', NAMES['postgres'], 'postgres')['Id'], 'psql', '-X', '-U', 'postgres', '-d', 'runasmidja', '-v', 'ON_ERROR_STOP=1',
        data='CREATE TABLE IF NOT EXISTS fixture_v02 (id integer PRIMARY KEY); INSERT INTO fixture_v02 VALUES (2) ON CONFLICT DO NOTHING;')
    stop()
    # An actual stopped vault must not resolve credentials from private delivery copies.
    try:
        provisioning_values()
    except urllib.error.URLError as error:
        require(isinstance(error.reason, ConnectionRefusedError), 'Outage test did not fail at the stopped vault connection')
    else:
        raise RuntimeError('Unavailable vault resolved credentials')
    no_consumers_running()
    # Neither the scoped provisioning nor runtime identity may use a local fallback.
    identity_path = STATE / 'runtime-role.json'
    original = read_private(identity_path)
    bad = json.loads(original)
    bad['secret_id'] = str(uuid.uuid4())
    replace_private(identity_path, json.dumps(bad))
    try:
        try:
            stack.up()
        except BaoError as error:
            require(error.status in (400, 403), 'Unexpected runtime-identity denial')
        else:
            raise RuntimeError('Denied runtime identity started consumers')
        no_consumers_running()
    finally:
        replace_private(identity_path, original)
    stack.up()
    require(provisioning_values() == values, 'Restart changed vault credential versions')
    present = podman('exec', owned('container', NAMES['postgres'], 'postgres')['Id'], 'psql', '-X', '-U', 'postgres', '-d', 'runasmidja', '-Atc',
                     'SELECT count(*) FROM fixture_v02 WHERE id=2').stdout.strip()
    require(present == '1', 'Restart lost database data')
    smoke()
    leakage(values, bootstrap_root)
    collisions()
    from qualification_valkey import qualify as qualify_valkey
    qualify_valkey()
    from qualification_openbao import qualify as qualify_openbao
    qualify_openbao()
    leakage(values, bootstrap_root)
    from qualification_postgres import qualify as qualify_postgres
    qualify_postgres()
    print('Real outage, root-revoked restart, version reuse and persistent PostgreSQL data: PASS')


if __name__ == '__main__':
    try:
        with fixture_lock():
            qualify()
    except (RuntimeError, KeyError, OSError, ValueError) as error:
        raise SystemExit(f'Service qualification failed ({type(error).__name__}); diagnostics withheld') from None
