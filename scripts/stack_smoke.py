"""Real service tests, including unauthorized paths and cache key isolation."""
import json
from stack_common import STATE, NAMES, bao, podman, valkey, read_private
from stack_vault import identity, provisioning_values, read_version, KEYS


def smoke():
    if STATE.stat().st_mode & 0o077:
        raise RuntimeError('Private stack directory permissions are too broad')
    if (STATE / 'bootstrap.json').exists():
        raise RuntimeError('Bootstrap root token retained after provisioning')
    for name in ('recovery.json', 'provision-role.json', 'runtime-role.json', 'postgres.password', 'app-db.password', 'valkey.password', 'bao.key'):
        read_private(STATE / name)
    from stack_resources import owned
    postgres_id = owned('container', NAMES['postgres'], 'postgres')['Id']
    from postgres_smoke import qualify as qualify_postgres
    values = provisioning_values()
    qualify_postgres(postgres_id, values)
    password = values['database_password']
    with identity('runtime') as token:
        data = read_version('runtime', token, KEYS[1:])
        if data['database_password'] != password:
            raise RuntimeError('Secret provisioning mismatch')
        try:
            bao('sys/mounts', token=token)
        except RuntimeError as error:
            if '(403)' not in str(error):
                raise
        else:
            raise RuntimeError('AppRole must not manage mounts')
        try:
            bao('runasmidja/data/provisioning', token=token)
        except RuntimeError as error:
            if '(403)' not in str(error):
                raise
        else:
            raise RuntimeError('AppRole read escaped runtime secret path')
    if not valkey('PING', authenticated=False).startswith(b'-NOAUTH'):
        raise RuntimeError('Unauthenticated cache request accepted')
    if valkey('PING') != b'+PONG':
        raise RuntimeError('Cache unavailable')
    if valkey('SET', 'other:smoke', 'bad').startswith(b'+'):
        raise RuntimeError('Cache ACL permits foreign prefix')
    if valkey('SET', 'runasmidja:smoke', 'ok', 'EX', '10') != b'+OK':
        raise RuntimeError('Cache write failed')
    if valkey('GET', 'runasmidja:smoke') != b'ok':
        raise RuntimeError('Cache read failed')
    if valkey('DEL', 'runasmidja:smoke') != b':1' or valkey('GET', 'runasmidja:smoke') is not None:
        raise RuntimeError('Cache deletion did not remove the value')
    with identity('provision') as token:
        for path, payload in (('sys/mounts', None), ('sys/tools/random', {'bytes': 32, 'format': 'hex'}),
                              ('runasmidja/data/provisioning', {'data': {}})):
            try:
                bao(path, payload, token)
            except RuntimeError as error:
                if '(403)' not in str(error):
                    raise
            else:
                raise RuntimeError('Provisioning identity exceeded read-only scope')
    print('PostgreSQL transaction/role, OpenBao scoped reads/denials, Valkey auth/ACL: PASS (expiry not qualified)')
