"""Expected nonsecret fixture settings shared by creation and inspection."""
import os
from stack_common import STATE, NAMES, NETWORK


def service_args(service):
    identity = f'{os.getuid()}:{os.getgid()}'
    if service == 'openbao':
        return ['-p', '127.0.0.1:18200:8200',
                '--userns', 'keep-id', '--user', identity, '--cap-drop', 'ALL', '--read-only',
                '-v', f'{STATE}/bao-config:/config:ro,Z', '-v', f'{STATE}/bao-data:/data:Z',
                '--tmpfs', '/audit:rw,noexec,nosuid,nodev,size=16777216,mode=1777']
    if service == 'postgres':
        return ['-p', '127.0.0.1:15432:5432',
                '--userns', 'keep-id:uid=999,gid=999', '--user', '999:999', '--cap-drop', 'ALL', '--read-only',
                '--tmpfs', '/var/run/postgresql:rw,noexec,nosuid,nodev,size=16777216,mode=1777',
                '--tmpfs', '/tmp:rw,noexec,nosuid,nodev,size=33554432,mode=1777',
                '-e', 'POSTGRES_PASSWORD_FILE=/run/secrets/postgres.password', '-e', 'POSTGRES_DB=runasmidja',
                '-e', 'POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256',
                '-v', f'{STATE}/pg-delivery:/run/secrets:ro,Z',
                '-v', NAMES['postgres'] + ':/var/lib/postgresql']
    if service == 'valkey':
        return ['-p', '127.0.0.1:16379:6379',
                '--userns', 'keep-id', '--user', identity, '--cap-drop', 'ALL', '--read-only',
                '-v', f'{STATE}/cache-delivery:/config:ro,Z']
    raise ValueError('Unknown fixture service')


def launch(service, image, labels, args):
    from valkey_image import arguments
    command = {'openbao': ['server', '-config=/config/bao.hcl'], 'postgres': []}
    tail = arguments(image) if service == 'valkey' else command[service]
    return ['run', '-d', '--name', NAMES[service], *labels,
            '--log-driver', 'k8s-file', '--log-opt', 'max-size=1048576',
            '--network', NETWORK, '--memory', '512m', '--cpus', '1', '--pids-limit', '128',
            '--security-opt', 'no-new-privileges', *args, image, *tail]


def require(condition):
    if not condition:
        raise RuntimeError('Refusing fixture configuration drift')


def infrastructure_profile(kind, info):
    if kind == 'network':
        require(info.get('driver') == 'bridge' and info.get('internal') is True
                and info.get('dns_enabled') is True and not info.get('options'))
    else:
        require(info.get('Driver') == 'local' and info.get('Options') == {}
                and info.get('Scope') == 'local')


def container_profile(service, image, image_id, info, labels):
    args = service_args(service)
    require(info['Image'].removeprefix('sha256:') == image_id.removeprefix('sha256:'))
    require(info['Config']['CreateCommand'][1:] == launch(service, image, labels, args))
    host = info['HostConfig']
    require(host['Memory'] == 512 * 1024**2 and host['CpuQuota'] == host['CpuPeriod'] == 100000
            and host['PidsLimit'] == 128 and host['Privileged'] is False
            and host['ReadonlyRootfs'] is True
            and host['SecurityOpt'] == ['no-new-privileges'])
    require(not info.get('EffectiveCaps') and not info.get('BoundingCaps'))
    require(set(info['NetworkSettings']['Networks']) == {NETWORK})
    address, port, target = args[args.index('-p') + 1].split(':')
    require(host['PortBindings'] == {target + '/tcp': [{'HostIp': address, 'HostPort': port}]})
    mounts = {}
    for i, flag in enumerate(args):
        if flag == '-v':
            source, destination, *options = args[i + 1].split(':')
            mounts[destination] = (source, 'ro' not in ','.join(options).split(','))
    observed = {m['Destination']: (m['Name'] if m['Type'] == 'volume' else m['Source'], m['RW'])
                for m in info['Mounts']}
    require(len(info['Mounts']) == len(mounts) and observed == mounts)
