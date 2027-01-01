#!/usr/bin/env python3
"""Real Podman logging/tmpfs bounds using only an individually admitted clean image."""
import json
import uuid
from pathlib import Path
from image_gate import ROOT, tool, provenance, scan
from process_limits import OutputLimitExceeded
from stack_common import podman, require_rootless
from stack_resources import check_storage_bounds
from qualification_container import temporary_container


def check_capacity(container):
    size = podman('exec', container, 'sh', '-c', "df -Pk /audit | tail -1 | awk '{print $2}'").stdout.strip()
    if size != '16384':
        raise RuntimeError('Live audit tmpfs capacity differs from 16 MiB')
    fill = podman('exec', container, 'dd', 'if=/dev/zero', 'of=/audit/fill', 'bs=1048576', 'count=17',
                  allowed=(0, 1), timeout=30)
    if fill.returncode != 1 or 'No space left on device' not in fill.stderr:
        raise RuntimeError('Expected audit ENOSPC was not observed')
    if podman('exec', container, 'stat', '-c', '%s', '/audit/fill').stdout.strip() != '16777216':
        raise RuntimeError('Unexpected effective audit capacity')
    podman('exec', container, 'rm', '/audit/fill')


def check_logs(container, log_path):
    # Write through PID 1 so the output exercises Podman log storage.
    podman('exec', container, 'sh', '-c',
           'dd if=/dev/zero bs=65536 count=64 > /proc/1/fd/1 2>/proc/1/fd/2 && '
           'printf "\\nbounds-complete\\n" > /proc/1/fd/1', timeout=30)
    # Successful capture proves that this is a working log source. A generic
    # Podman error or timeout is not a witness of a capture budget violation.
    log = podman('logs', '--tail', '2000', container, output_limit=2 * 1024 * 1024, timeout=5)
    if 'bounds-complete' not in log.stdout or len(log.stdout) <= 128:
        raise RuntimeError('Missing actual log flood witness')
    if not 128 < Path(log_path).stat().st_size <= 1048576 + 65536:
        raise RuntimeError('Live log size outside bounded record tolerance')
    try:
        podman('logs', '--tail', '2000', container, output_limit=128, timeout=5)
    except OutputLimitExceeded:
        return
    raise RuntimeError('Actual log flood bypassed capture budget')


def qualify():
    require_rootless()
    policy = json.loads((ROOT / 'deploy/podman/image-policy.json').read_text())
    image = policy['wolfi-base']['image']
    provenance('wolfi-base', image, policy, tool('cosign'))
    if not scan('wolfi-base', image, tool('trivy'))[0]:
        raise RuntimeError('Bounds test image not admitted')
    owner = str(uuid.uuid4())
    flags = ['--log-driver', 'k8s-file', '--log-opt', 'max-size=1048576',
             '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
             '--memory', '64m', '--pids-limit', '32', '--tmpfs', '/audit:rw,noexec,nosuid,nodev,size=16777216',
             '--entrypoint', 'sh']
    with temporary_container('runasmidja-bounds-' + owner, owner, image, flags, '-c', 'sleep 120') as (container, inspect):
        podman('start', container)
        info = inspect()
        check_storage_bounds('openbao', info)
        check_capacity(container)
        check_logs(container, info['HostConfig']['LogConfig']['Path'])
    print('Actual 16 MiB audit ENOSPC, 1 MiB log rotation and bounded log capture: PASS')


if __name__ == '__main__':
    qualify()
