"""Minimum project/service/instance ownership before fixture mutations."""
import json
import re
from contextvars import ContextVar
from fixture_profile import container_profile, infrastructure_profile, launch
from stack_common import STATE, NETWORK, NAMES, podman, private, read_private


SWITCH_SOURCE = ContextVar('allow_pinned_openbao_switch_source', default=False)


class UnownedFixture(RuntimeError):
    """The inspected fixture lacked the requested project/service labels."""


def labels(service):
    identity = json.loads(read_private(STATE / 'owner.json'))['instance']
    return {'io.runasmidja.scope': 'development', 'io.runasmidja.project': 'runasmidja',
            'io.runasmidja.service': service, 'io.runasmidja.instance': identity}


def owned(kind, name, service, *, created=False):
    receipt = STATE / f'{kind}-identity.json'
    if podman(kind, 'exists', name, allowed=(0, 1)).returncode:
        if kind != 'container' and (created or receipt.exists() or receipt.is_symlink()):
            raise RuntimeError('Previously owned infrastructure is missing')
        return None
    info = json.loads(podman(kind, 'inspect', name).stdout)[0]
    actual = (info.get('Config', {}).get('Labels', {}) if kind == 'container'
              else info.get('labels', {}) if kind == 'network' else info.get('Labels', {}))
    if not isinstance(actual, dict) or any(actual.get(k) != v for k, v in labels(service).items()):
        raise UnownedFixture(f'Refusing unowned {kind} fixture')
    if kind == 'container':
        if not re.fullmatch(r'[0-9a-f]{64}', info.get('Id', '')):
            raise RuntimeError('Invalid fixture container ID')
        image = retained_image(service)
        if service == 'openbao' and SWITCH_SOURCE.get():
            from openbao_image import pins, cached_image
            # Switching may inspect either reviewed launch profile. The target
            # still needs fresh scanner admission before entering this context.
            official = pins()['upstream']['image']
            image = official if official in info['Config']['CreateCommand'] else cached_image()
        image_id = podman('image', 'inspect', image, '--format', '{{.Id}}').stdout.strip()
        container_profile(service, image, image_id, info, label_args(service))
    else:
        infrastructure_profile(kind, info)
        identity = infrastructure_identity(kind, info, name)
        if created:
            private(receipt, json.dumps(identity))
        elif json.loads(read_private(receipt)) != identity:
            raise RuntimeError('Refusing replaced fixture infrastructure')
    return info


def infrastructure_identity(kind, info, name):
    if kind == 'network':
        if info.get('name') != name or not re.fullmatch(r'[0-9a-f]{64}', info.get('id', '')):
            raise RuntimeError('Network identity missing')
        return [name, info['id'], info['subnets'], info['ipam_options']]
    if info.get('Name') != name or not info.get('CreatedAt') or not info.get('Mountpoint'):
        raise RuntimeError('Volume identity missing')
    return [name, info['CreatedAt'], info['Mountpoint']]


def retained_image(service):
    """Read only local identities when checking an existing resource, including stop."""
    from stack_common import INSTANCE
    from valkey_image import selected_image
    from openbao_image import STATE as bao_cache, pins, profile
    from postgres_image import STATE as pg_cache
    if service == 'valkey':
        return selected_image(INSTANCE)
    if service == 'openbao' and profile() == 'official':
        return pins()['upstream']['image']
    cache = bao_cache if service == 'openbao' else pg_cache
    return json.loads(read_private(cache / 'receipt.json'))['image']


def preflight():
    owned('network', NETWORK, 'network')
    owned('volume', NAMES['postgres'], 'postgres')
    for service, name in NAMES.items():
        owned('container', name, service)


def label_args(service):
    args = []
    for key, value in labels(service).items():
        args += ['--label', key + '=' + value]
    return args


def infrastructure():
    if not owned('network', NETWORK, 'network'):
        podman('network', 'create', '--internal', *label_args('network'), NETWORK)
        owned('network', NETWORK, 'network', created=True)
    if not owned('volume', NAMES['postgres'], 'postgres'):
        podman('volume', 'create', *label_args('postgres'), NAMES['postgres'])
        owned('volume', NAMES['postgres'], 'postgres', created=True)


def check_storage_bounds(service, info):
    log = info.get('HostConfig', {}).get('LogConfig', {})
    # Podman reports the effective size as a display string and Config=null.
    size = (log.get('Config') or {}).get('max-size', log.get('Size'))
    if log.get('Type') != 'k8s-file' or size not in ('1048576', '1.049MB'):
        raise RuntimeError('Fixture needs explicit security-bounds upgrade')
    if service == 'openbao':
        options = set(info.get('HostConfig', {}).get('Tmpfs', {}).get('/audit', '').split(','))
        if not {'rw', 'noexec', 'nosuid', 'nodev'}.issubset(options) or not (
                {'size=16777216', 'size=16m'} & options):
            raise RuntimeError('Vault needs bounded audit sink upgrade')


def start_container(service, image, args):
    name = NAMES[service]
    info = owned('container', name, service)
    if info:
        expected = podman('image', 'inspect', image, '--format', '{{.Id}}').stdout.strip()
        if not expected or info.get('Image', '').removeprefix('sha256:') != expected.removeprefix('sha256:'):
            raise RuntimeError('Refusing fixture image drift')
        check_storage_bounds(service, info)
        if not info['State']['Running']:
            podman('start', info['Id'])
        return
    podman(*launch(service, image, label_args(service), args))


def stop():
    # Check everything before stopping anything; collisions never cause partial mutation.
    preflight()
    for service, name in NAMES.items():
        info = owned('container', name, service)
        if info and info['State']['Running']:
            if service == 'openbao':
                from audit_evidence import snapshot_audit
                snapshot_audit(info)
            podman('stop', info['Id'])
    print('Owned test containers stopped; data retained.')


def upgrade_bounds(images):
    """Explicitly recreate only verified fixture containers; retain all data/custody."""
    preflight()
    captured = {}
    for service, name in NAMES.items():
        info = owned('container', name, service)
        if not info:
            continue
        expected = podman('image', 'inspect', images[service], '--format', '{{.Id}}').stdout.strip()
        if info.get('Image', '').removeprefix('sha256:') != expected.removeprefix('sha256:'):
            raise RuntimeError('Image drift blocks bounds upgrade')
        mounts = {m['Destination']: m for m in info.get('Mounts', [])}
        if service == 'postgres' and mounts.get('/var/lib/postgresql', {}).get('Name') != NAMES['postgres']:
            raise RuntimeError('Database volume drift blocks bounds upgrade')
        captured[service] = info['Id']
        if service == 'openbao' and mounts.get('/data', {}).get('Source') != str(STATE / 'bao-data'):
            raise RuntimeError('Vault data drift blocks bounds upgrade')
    stop()
    for service, identity in captured.items():
        current = owned('container', NAMES[service], service)
        if not current or current['Id'] != identity or current['State']['Running']:
            raise RuntimeError('Bounds upgrade lost captured container custody')
        podman('rm', identity)
    print('Verified fixture containers removed for bounds upgrade; all data/custody retained.')
