#!/usr/bin/env python3
"""Rootless OpenBao-first test fixture; never a production bootstrap."""
import argparse
import json
import os
from stack_common import ROOT, STATE, NAMES, require_rootless, podman, read_private, wait_for
from stack_files import files, fixture_lock
from secret_delivery import delivery
from stack_resources import infrastructure, owned, preflight, start_container, stop, upgrade_bounds
from fixture_profile import service_args
from stack_vault import bootstrap, provisioning_values, runtime_values, revoke_root
from image_gate import verify_images
from postgres_image import fixture_images


def up():
    require_rootless()
    from valkey_image import selected_image
    from stack_common import INSTANCE
    selected_image(INSTANCE)
    preflight()
    files()
    images = fixture_images()
    verify_images(images, development=True)
    for image in images.values():
        if podman('image', 'exists', image, allowed=(0, 1)).returncode:
            podman('pull', image)
    infrastructure()
    start_container('openbao', images['openbao'], service_args('openbao'))
    root = bootstrap()
    # No consumer is started and no delivery copy is read without a fresh scoped vault read.
    values = provisioning_values()
    if runtime_values() != {k: values[k] for k in ('database_password', 'valkey_password')}:
        raise RuntimeError('Scoped runtime retrieval mismatch')
    with delivery('postgres', values['postgres_admin_password']):
        start_container('postgres', images['postgres'], service_args('postgres'))
        postgres_id = owned('container', NAMES['postgres'], 'postgres')['Id']
        wait_for(lambda: podman('exec', postgres_id, 'pg_isready', '-h', '127.0.0.1', '-U', 'postgres', allowed=(0, 1, 2)).returncode == 0)
    podman('exec', '--user', 'postgres', postgres_id, 'sh', '-c',
        "sed -i '/^[[:space:]]*host/s/[[:space:]]trust[[:space:]]*$/ scram-sha-256/' \"$PGDATA/pg_hba.conf\"")
    podman('exec', postgres_id, 'psql', '-U', 'postgres', '-Atc', 'SELECT pg_reload_conf()')
    password = values['database_password']  # exactly 64 lowercase hex, validated before SQL
    sql = """SELECT 'CREATE ROLE runasmidja LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname='runasmidja')\\gexec
GRANT CONNECT ON DATABASE runasmidja TO runasmidja;
"""
    podman('exec', '-i', postgres_id, 'psql', '-U', 'postgres', '-d', 'runasmidja',
        '-v', 'ON_ERROR_STOP=1', data=sql)
    # psql derives the verifier on the client; plaintext is never SQL text.
    podman('exec', '-i', postgres_id, 'psql', '-X', '-U', 'postgres', '-d', 'runasmidja',
           '-v', 'ON_ERROR_STOP=1', '-c', r'\password runasmidja', data=(password + '\n') * 2)
    with delivery('valkey', values['valkey_password']):
        start_container('valkey', images['valkey'], service_args('valkey'))
        from stack_common import valkey
        wait_for(lambda: valkey('PING') == b'+PONG')
    revoke_root(root)
    print('OpenBao-first development stack ready; scoped credentials verified; bootstrap root revoked.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('up', 'stop', 'status', 'smoke', 'upgrade-bounds'))
    action = parser.parse_args().action
    if action == 'status':
        for service, name in NAMES.items():
            result = podman('inspect', '--format', '{{.State.Status}}', name, allowed=(0, 125))
            print(service + ': ' + (result.stdout.strip() or 'absent'))
        return
    with fixture_lock():
        if action == 'up':
            up()
        elif action == 'stop':
            stop()
        elif action == 'upgrade-bounds':
            upgrade_bounds(fixture_images())
        else:
            preflight()
            verify_images(fixture_images(), development=True)
            from stack_smoke import smoke
            smoke()


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, KeyError, OSError, ValueError) as error:
        # Typed HTTP errors are redacted; arbitrary parser/OS errors can contain sensitive input.
        raise SystemExit(f'Stack failed ({type(error).__name__}); private diagnostics withheld') from None
