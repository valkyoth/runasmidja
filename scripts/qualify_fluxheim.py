#!/usr/bin/env python3
"""Exercise the official Fluxheim image on a private loopback network."""
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from qualification_container import temporary_container
from smoke_probe import require, scratch_image
from stack_common import ROOT, podman, require_rootless
from strict_json import parse_json

CONFIG = ROOT / 'deploy/podman/fluxheim'
CLIENT = ROOT / 'scripts/fluxheim_client.py'


def image(lock):
    ref = lock['image']
    require(re.fullmatch(r'ghcr\.io/valkyoth/fluxheim@sha256:[a-f0-9]{64}', ref)
            and re.fullmatch(r'[0-9a-f]{64}', lock['config'])
            and lock['variant'] == 'proxy-wolfi', 'Expected the pinned official proxy')
    if podman('image', 'exists', ref, allowed=(0, 1)).returncode:
        podman('pull', '--platform', 'linux/amd64', ref)
    [info] = parse_json(podman('image', 'inspect', ref).stdout)
    labels = info['Labels']
    require(info['Id'].removeprefix('sha256:') == lock['config'] and ref in info['RepoDigests']
            and info['Os'] == 'linux' and info['Architecture'] == 'amd64'
            and labels['org.opencontainers.image.source'] == 'https://github.com/valkyoth/fluxheim'
            and labels['org.opencontainers.image.revision'] == lock['revision']
            and labels['org.opencontainers.image.version'] == lock['version']
            and labels['org.opencontainers.image.base.name'] == lock['base']
            and labels['io.fluxheim.runtime-refresh'] == lock['refresh'], 'Proxy identity drift')
    return 'sha256:' + lock['config']


def options(network, memory, tasks):
    return ['--network', network, '--pull=never', '--user', '65532:65532',
            '--read-only', '--read-only-tmpfs=false', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges', '--http-proxy=false',
            '--memory', memory, '--memory-swap', memory, '--pids-limit', tasks,
            '--cpus', '1', '--log-driver', 'none']


def live(inspect):
    info = inspect()
    host = info['HostConfig']
    require(info['State']['Running'] and host['ReadonlyRootfs'] and not host['Privileged']
            and not host['PortBindings'] and info['Config']['User'] == '65532:65532'
            and not info.get('EffectiveCaps') and 'no-new-privileges' in host['SecurityOpt'],
            'Unexpected privileges or exposure')
    proxy = host['NetworkMode'] == 'none'
    memory = (256 if proxy else 32) * 1024 * 1024
    require(host['Memory'] == host['MemorySwap'] == memory
            and host['PidsLimit'] == (64 if proxy else 16)
            and host['CpuPeriod'] == host['CpuQuota'] == 100000, 'Runtime limits drifted')
    return info


def exercise(inspect, case):
    info = live(inspect)
    pid = info['State']['Pid']
    require(type(pid) is int and pid > 0 and info['HostConfig']['NetworkMode'] == 'none',
            'Proxy requires an isolated local namespace')
    # Join only the network namespace. Drop namespace capabilities and use an
    # unprivileged mapped UID before any client code or test traffic runs.
    result = podman('unshare', 'nsenter', f'--net=/proc/{pid}/ns/net', '--',
                    'setpriv', '--bounding-set=-all', '--no-new-privs', '--clear-groups',
                    '--reuid=65532', '--regid=65532', '--', '/usr/bin/python3',
                    '-I', '-B', '-S', '-', case, data=CLIENT.read_bytes(), timeout=40)
    require(result.stdout.strip() == case + ' PASS' and live(inspect)['State']['Pid'] == pid,
            'No stable proxy result')
    print('Fluxheim ' + case + ': PASS', flush=True)


def main():
    # The worker must share a local network namespace with the exact engine.
    for name in ('CONTAINER_HOST', 'CONTAINER_CONNECTION'):
        os.environ.pop(name, None)
    require_rootless()
    os.chdir(ROOT)
    proxy = image(parse_json((CONFIG / 'image.lock.json').read_bytes()))
    subprocess.run(['cargo', 'build', '--locked', '--release', '-p', 'runasmidja-server',
                    '--target-dir', 'target'], timeout=180, check=True)
    backend, _ = scratch_image()
    owner = uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as temporary:
        config = Path(temporary) / 'health.toml'
        shutil.copyfile(CONFIG / 'health.toml', config)
        config.chmod(0o644)
        args = options('none', '256m', '64') + [
            '--tmpfs', '/run/fluxheim:rw,noexec,nosuid,nodev,size=1048576,mode=0755',
            '-v', f'{config}:/etc/fluxheim/health.toml:ro,Z']
        with temporary_container('runasmidja-edge-' + owner, owner, proxy, args,
                                 '--config', '/etc/fluxheim/health.toml') as (edge, inspect):
            podman('start', edge)
            exercise(inspect, 'native')
            flags = options('container:' + edge, '32m', '16')
            with temporary_container('runasmidja-health-' + owner, owner, backend, flags) as (app, check):
                for attempt in range(2):
                    check()
                    podman('start', app)
                    live(check)
                    exercise(inspect, 'container')
                    if not attempt:
                        live(check)
                        podman('stop', '--time', '2', app)
                        exercise(inspect, 'outage')
            inspect()
            podman('restart', '--time', '3', edge)
            exercise(inspect, 'native')


if __name__ == '__main__':
    main()
