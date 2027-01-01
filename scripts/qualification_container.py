"""ID and owner checks for one-use, rootless Podman qualification containers."""
from contextlib import contextmanager
import re
from strict_json import parse_json
from stack_common import podman

LABEL = 'io.runasmidja.qualification'


def owned(container, owner, image_id):
    if not re.fullmatch(r'[0-9a-f]{64}', container) or not re.fullmatch(r'[0-9a-f]{64}', image_id):
        raise RuntimeError('Invalid qualification container identity')
    inspected = parse_json(podman('container', 'inspect', container).stdout)
    if not isinstance(inspected, list) or len(inspected) != 1:
        raise RuntimeError('Ambiguous qualification container inspection')
    info = inspected[0]
    if (info.get('Id') != container or info.get('Config', {}).get('Labels', {}).get(LABEL) != owner
            or info.get('Image') not in (image_id, 'sha256:' + image_id)):
        raise RuntimeError('Qualification container ownership or image changed')
    return info


@contextmanager
def temporary_container(name, owner, image, flags, *command):
    image_id = podman('image', 'inspect', image, '--format', '{{.Id}}').stdout.strip().removeprefix('sha256:')
    if not re.fullmatch(r'[0-9a-f]{64}', image_id):
        raise RuntimeError('Invalid admitted image identity')
    container = podman('create', '--name', name, '--label', LABEL + '=' + owner,
                       *flags, image, *command).stdout.strip()
    try:
        owned(container, owner, image_id)
        yield container, lambda: owned(container, owner, image_id)
    finally:
        owned(container, owner, image_id)
        podman('rm', '-f', container)
