"""Authenticated PostgreSQL qualification against the owned fixture container."""
import json
import re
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
    if role not in ('postgres', 'runasmidja') or not re.fullmatch(r'[0-9a-f]{64}', password):
        raise ValueError('Invalid fixture login')
    commands = [arg for statement in statements for arg in ('-c', statement)]
    # No TTY: psql's forced password prompt reads the single line from stdin.
    return podman('exec', '-i', '--env', 'LC_ALL=C', container,
                  'psql', '-X', '-W', '-qAt', '-v', 'ON_ERROR_STOP=1',
                  '-v', 'VERBOSITY=sqlstate', '-h', '127.0.0.1', '-U', role,
                  '-d', 'runasmidja', *commands, data=password + '\n',
                  allowed=allowed, timeout=15)


def verify_authentication(container):
    """Check selected immutable file, ordered rules and verifier scheme before provisioning."""
    result = podman('exec', container, 'psql', '-X', '-qAt', '-v', 'ON_ERROR_STOP=1',
                    '-U', 'postgres', '-d', 'runasmidja', '-c', 'SHOW hba_file',
                    '-c', 'SHOW password_encryption',
                    '-c', """SELECT type, database, user_name, address, auth_method,
                            (error IS NULL AND options IS NULL)
                            FROM pg_hba_file_rules ORDER BY rule_number""", timeout=15)
    if result.stdout.splitlines() != [
            '/etc/runasmidja-pg-hba.conf', 'scram-sha-256',
            'local|{all}|{postgres}||peer|t',
            'host|{runasmidja}|{postgres,runasmidja}|all|scram-sha-256|t']:
        raise RuntimeError('Unexpected PostgreSQL authentication policy')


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
    if denied.returncode != 1 or denied.stderr.removeprefix('Password: ').strip() != 'ERROR:  42501':
        raise RuntimeError('Expected PostgreSQL insufficient privilege denial')
    for role, actual in (('runasmidja', password), ('postgres', values['postgres_admin_password'])):
        wrong = session(container, role, '0' * 64 if actual != '0' * 64 else '1' * 64,
                        ('SELECT current_user',), allowed=(0, 2))
        if wrong.returncode != 2 or f'password authentication failed for user "{role}"' not in wrong.stderr:
            raise RuntimeError('Expected PostgreSQL password authentication denial')
