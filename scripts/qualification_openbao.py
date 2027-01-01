#!/usr/bin/env python3
"""Actual Wolfi vault identity, built-in storage/auth and audit exhaustion checks."""
import json
import os
import tempfile
import uuid
from pathlib import Path
from stack_common import STATE, NAMES, podman, bao, BaoError
from stack_resources import owned
from stack_vault import identity, runtime_values, read_version, KEYS
from openbao_image import selected_image, pins
from openbao_material import static_binary
from smoke_probe import require


def audit_size(captured):
    raw = podman('exec', captured, 'stat', '-c', '%s', '/audit/audit.log',
                 output_limit=128, timeout=5).stdout.strip()
    require(raw.isascii() and raw.isdecimal() and 0 < int(raw) <= 16 * 1024 * 1024,
            'Invalid audit size')
    return int(raw)


def exhaust_tail(captured, token):
    # ENOSPC on the filler does not consume spare bytes in the last allocated
    # audit page. Only use already-forbidden, read-only requests to exhaust it.
    size = audit_size(captured)
    page = os.sysconf('SC_PAGE_SIZE')
    require(0 < page <= 65536, 'Unsupported audit page size')
    limit = size + (-size % page)
    for _ in range(8):
        if size == limit:
            return
        try:
            bao('runasmidja/data/provisioning', token=token)
        except BaoError as error:
            require(error.status in (403, 500, 503), 'Unexpected audit tail response')
        else:
            raise RuntimeError('Runtime role escaped its read scope')
        updated = audit_size(captured)
        require(size < updated <= limit, 'Audit tail did not grow within the last page')
        size = updated
    require(size == limit, 'Audit sink did not reach the page boundary')


def audit_full(on_full=None):
    info = owned('container', NAMES['openbao'], 'openbao')
    captured = info['Id']
    path = '/audit/qualification-' + str(uuid.uuid4())
    before = runtime_values()
    with identity('runtime') as token:
        try:
            fill = podman('exec', captured, 'dd', 'if=/dev/zero', 'of=' + path,
                          'bs=1048576', 'count=17', allowed=(0, 1), timeout=30)
            require(fill.returncode == 1 and 'No space left on device' in fill.stderr,
                    'Vault audit tmpfs did not reach ENOSPC')
            exhaust_tail(captured, token)
            try:
                read_version('runtime', token, KEYS[1:])
            except BaoError as error:
                require(error.status in (500, 503), 'Audit-full failure was not a server refusal')
            else:
                raise RuntimeError('Audited vault read succeeded with full audit sink')
            if on_full is not None:
                on_full()
        finally:
            require(owned('container', NAMES['openbao'], 'openbao')['Id'] == captured,
                    'Vault audit cleanup ownership changed')
            podman('exec', captured, 'rm', '-f', path)
        require(read_version('runtime', token, KEYS[1:]) == before, 'Audit recovery changed credentials')
    print('Actual vault audit ENOSPC blocks audited access; removal restores scoped access: PASS')


def qualify():
    image = selected_image()
    info = owned('container', NAMES['openbao'], 'openbao')
    require(info and info['State']['Running'], 'Owned vault is unavailable')
    expected = podman('image', 'inspect', image, '--format', '{{.Id}}').stdout.strip()
    require(info['Image'].removeprefix('sha256:') == expected.removeprefix('sha256:'), 'Vault image mismatch')
    require(os.getuid() != 0 and info['Config'].get('User') == f'{os.getuid()}:{os.getgid()}', 'Vault user mismatch')
    require(not info.get('EffectiveCaps') and not info.get('BoundingCaps'), 'Vault capabilities remain')
    from qualification_valkey import kernel
    kernel(info)  # identical 512 MiB / one CPU / 128 PID fixture limits
    host = info['HostConfig']
    require(host.get('ReadonlyRootfs') is True, 'Vault root filesystem must be read-only')
    require(host.get('Privileged') is False and 'no-new-privileges' in host.get('SecurityOpt', []), 'Vault privilege drift')
    require(host.get('Memory') == 536870912 and host.get('PidsLimit') == 128 and
            host.get('CpuQuota') == 100000, 'Vault limit drift')
    require(bao('sys/health')['version'] == pins()['version'], 'Vault version mismatch')
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        binary = Path(folder) / 'bao'
        podman('cp', info['Id'] + ':/usr/bin/bao', str(binary))
        static_binary(binary, pins()['binary_sha256'])
        if image != pins()['upstream']['image']:
            release = Path(folder) / 'os-release'
            podman('cp', info['Id'] + ':/etc/os-release', str(release))
            require(release.stat().st_size < 4096 and 'ID=wolfi' in release.read_text().splitlines(), 'Vault base mismatch')
    audit_full()
    print('Actual OpenBao version/static executable/base, scoped auth and audit recovery: PASS')


if __name__ == '__main__':
    from stack_files import fixture_lock
    with fixture_lock(): qualify()
