"""Real service tests, including unauthorized paths and cache key isolation."""
from stack_common import STATE, NAMES, BaoError, bao, read_private
from stack_vault import identity, provisioning_values, read_version, KEYS


def require_denied(path, payload, token):
    try:
        bao(path, payload, token)
    except BaoError as error:
        if error.status == 403:
            return
        raise
    raise RuntimeError('AppRole exceeded read-only scope')


def smoke():
    if STATE.stat().st_mode & 0o077:
        raise RuntimeError('Private stack directory permissions are too broad')
    if (STATE / 'bootstrap.json').exists():
        raise RuntimeError('Bootstrap root token retained after provisioning')
    for name in ('recovery.json', 'provision-role.json', 'runtime-role.json', 'bao.key'):
        read_private(STATE / name)
    for directory in ('pg-delivery', 'cache-delivery'):
        if any((STATE / directory).iterdir()):
            raise RuntimeError('Service delivery file retained')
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
        require_denied('sys/mounts', None, token)
        require_denied('runasmidja/data/provisioning', None, token)
    from valkey_smoke import qualify as qualify_valkey
    qualify_valkey(data['valkey_password'])
    with identity('provision') as token:
        for path, payload in (('sys/mounts', None), ('runasmidja/data/runtime', None), ('sys/tools/random', {'bytes': 32, 'format': 'hex'}),
                              ('runasmidja/data/provisioning', {'data': {}})):
            require_denied(path, payload, token)
    print('PostgreSQL transaction/role, OpenBao scoped reads/denials, Valkey auth/ACL/countdown/expiration: PASS')
