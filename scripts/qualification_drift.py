"""Verify effective drift refusal on the running, disposable Valkey fixture."""
import json
from stack_common import NAMES, podman
from stack_files import fixture_lock
from stack_resources import owned, stop, preflight


def qualify():
    preflight()
    initial = {s: owned('container', n, s) for s, n in NAMES.items()}
    if not all(info and info['State']['Running'] for info in initial.values()):
        raise RuntimeError('Drift qualification requires the running test fixture')
    cache_id = initial['valkey']['Id']
    try:
        podman('update', '--cpus', '0.5', cache_id)
        try:
            stop()
        except RuntimeError as error:
            if str(error) != 'Refusing fixture configuration drift':
                raise
        else:
            raise RuntimeError('Stop accepted changed CPU quota')
        for info in initial.values():
            current = json.loads(podman('container', 'inspect', info['Id']).stdout)[0]
            if not current['State']['Running']:
                raise RuntimeError('Stop partially mutated fixture after drift')
    finally:
        podman('update', '--cpus', '1', cache_id)
    preflight()
    print('Changed effective CPU quota refused before any stop; running identities restored: PASS')


if __name__ == '__main__':
    with fixture_lock():
        qualify()
