"""Authenticated PostgreSQL qualification against the owned fixture container."""
import json
from stack_common import ROOT, podman

# A session-local table survives ROLLBACK; its transactional row must not.
TRANSACTION = (
    "SELECT current_user, current_database(), current_setting('server_version')",
    """SELECT rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR
       rolreplication OR rolbypassrls) AND NOT EXISTS
       (SELECT FROM pg_auth_members WHERE member = pg_roles.oid)
       FROM pg_roles WHERE rolname = current_user""",
    "CREATE TEMP TABLE fixture_rollback (id integer PRIMARY KEY)",
    "BEGIN",
    "INSERT INTO fixture_rollback VALUES (1)",
    "SELECT count(*) FROM fixture_rollback",
    "ROLLBACK",
    "SELECT count(*) FROM fixture_rollback",
)


def session(container, role, password, statements, *, allowed=(0,)):
    commands = [arg for statement in statements for arg in ('-c', statement)]
    # Pass only fixed command arguments into the shell. Password arrives on stdin.
    return podman('exec', '-i', container, 'sh', '-c',
                  'IFS= read -r PGPASSWORD || exit 4; export PGPASSWORD LC_ALL=C; exec "$@"',
                  'fixture', 'psql', '-X', '-w', '-qAt', '-v', 'ON_ERROR_STOP=1',
                  '-v', 'VERBOSITY=sqlstate', '-h', '127.0.0.1', '-U', role,
                  '-d', 'runasmidja', *commands, data=password + '\n',
                  allowed=allowed, timeout=15)


def verify_publication(container):
    ports = podman('port', container).stdout.splitlines()
    if ports != ['5432/tcp -> 127.0.0.1:15432']:
        raise RuntimeError('Effective PostgreSQL port publication differs from loopback profile')


def qualify(container, values):
    version = json.loads((ROOT / 'deploy/podman/postgres/source.lock.json').read_text())['version']
    admin = session(container, 'postgres', values['postgres_admin_password'], ('SELECT current_user',))
    if admin.stdout.splitlines() != ['postgres']:
        raise RuntimeError('Vault administrator login verification failed')
    password = values['database_password']
    result = session(container, 'runasmidja', password, TRANSACTION)
    if result.stdout.splitlines() != [f'runasmidja|runasmidja|{version}', 't', '1', '0']:
        raise RuntimeError('Runtime identity, version, privileges or rollback verification failed')
    denied = session(container, 'runasmidja', password, ('SELECT rolpassword FROM pg_authid LIMIT 0',), allowed=(0, 1))
    if denied.returncode != 1 or denied.stderr.strip() != 'ERROR:  42501':
        raise RuntimeError('Expected PostgreSQL insufficient privilege denial')
    wrong = session(container, 'runasmidja', 'deliberately-invalid-test-password',
                    ('SELECT current_user',), allowed=(0, 2))
    if wrong.returncode != 2 or 'password authentication failed for user "runasmidja"' not in wrong.stderr:
        raise RuntimeError('Expected PostgreSQL password authentication denial')
