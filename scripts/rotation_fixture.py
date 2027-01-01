"""Install two isolated logical key slots only for the rotation exercise."""
import re
from contextlib import contextmanager

from build_identity_fixture import approle
from stack_common import INSTANCE, STATE, BaoError, bao, private, read_private
from stack_vault import REVOKE, ROLE_ID, identity, create_once, read_version, scoped_grant
from smoke_probe import require

MANAGER = 'rotation-manager'
CONTROL = 'runasmidja/data/rotation/active'
FLOOR = 'rotation-floor'
TTL = 4
ABSOLUTE_MAX = 15


def rotation_fixture(name):
    return isinstance(name, str) and bool(re.fullmatch('v019-rotation-[a-f0-9]{12}', name))


def reader(epoch):
    if type(epoch) is not int or epoch not in (1, 2):
        raise ValueError('Unsupported rotation epoch')
    return f'rotation-reader-{epoch}'


def slot(epoch):
    reader(epoch)
    return 'rotation/' + str(epoch)


def read_slot(epoch, token):
    return read_version(slot(epoch), token, ('credential',))['credential']


def random_value(token):
    result = bao('sys/tools/random', {'bytes': 32, 'format': 'hex'}, token)['data']['random_bytes']
    require(isinstance(result, str) and re.fullmatch('[a-f0-9]{64}', result), 'Invalid issued credential')
    return result


def create_slot(epoch, token):
    try:
        return read_slot(epoch, token)
    except BaoError as error:
        if error.status != 404:
            raise
    # CAS zero never overwrites an existing or deleted version.
    return create_once(slot(epoch), {'credential': random_value(token)}, token)['credential']


def manager_policy():
    text = REVOKE
    for epoch in (1, 2):
        path = 'auth/approle/role/' + reader(epoch)
        text += f'path "{path}/role-id" {{ capabilities = ["read"] }}\n'
        text += f'path "{path}/secret-id" {{ capabilities = ["update"] }}\n'
    return text + '''path "sys/tools/random" { capabilities = ["update"] }
path "runasmidja/data/rotation/active" { capabilities = ["read", "update"] }
path "runasmidja/data/rotation/1" { capabilities = ["read"] }
path "runasmidja/data/rotation/2" { capabilities = ["create", "read"] }
path "runasmidja/metadata/rotation/2" { capabilities = ["read"] }
path "runasmidja/delete/rotation/1" { capabilities = ["update"] }
path "runasmidja/delete/rotation/2" { capabilities = ["update"] }
path "runasmidja/undelete/rotation/2" { capabilities = ["update"] }
'''


def configure(root):
    require(rotation_fixture(INSTANCE), 'Private rotation fixture required')
    for epoch in (1, 2):
        name = reader(epoch)
        policy = (REVOKE + 'path "auth/token/renew-self" { capabilities = ["update"] }\n'
                  + f'path "{CONTROL}" {{ capabilities = ["read"] }}\n'
                  + f'path "runasmidja/data/{slot(epoch)}" {{ capabilities = ["read"] }}')
        bao('sys/policies/acl/' + name, {'policy': policy}, root, 'PUT')
        bao('auth/approle/role/' + name, {
            'token_policies': [name], 'token_ttl': TTL, 'token_explicit_max_ttl': ABSOLUTE_MAX,
            'secret_id_ttl': 30, 'secret_id_num_uses': 1, 'token_no_default_policy': True}, root)
    bao('sys/policies/acl/' + MANAGER, {'policy': manager_policy()}, root, 'PUT')
    approle(MANAGER, [MANAGER], root)
    create_slot(1, root)
    try:
        bao(CONTROL, token=root)
    except BaoError as error:
        if error.status != 404:
            raise
        bao(CONTROL, {'options': {'cas': 0}, 'data': {'epoch': '1'}}, root)
    if active(root) != 1:
        raise RuntimeError('Unexpected bootstrap epoch')
    path = STATE / FLOOR
    if not path.exists():
        private(path, '1')
    require(read_private(path) == '1', 'Unexpected bootstrap floor')


def checked_epoch(document):
    data = document['data']
    meta = data['metadata']
    epoch = meta.get('version')
    reader(epoch)
    require(meta.get('deletion_time') == '' and meta.get('destroyed') is False
            and data['data'] == {'epoch': str(epoch)}, 'Invalid rotation policy')
    return epoch


def active(token):
    return checked_epoch(bao(CONTROL, token=token))


def issue(epoch):
    require(rotation_fixture(INSTANCE), 'Invalid rotation instance')
    path = 'auth/approle/role/' + reader(epoch)
    with identity(MANAGER) as manager:
        role_id = bao(path + '/role-id', token=manager)['data']['role_id']
        record = bao(path + '/secret-id', {}, manager)['data']
    require(type(record.get('secret_id_num_uses')) is int and record['secret_id_num_uses'] == 1
            and type(record.get('secret_id_ttl')) is int and 0 < record['secret_id_ttl'] <= 30,
            'Unexpected single-use identity')
    login = {'role_id': role_id, 'secret_id': record['secret_id']}
    require(all(isinstance(value, str) and ROLE_ID.fullmatch(value) for value in login.values()),
            'Unexpected role credential')
    return login


@contextmanager
def grant(epoch):
    login = issue(epoch)
    auth = bao('auth/approle/login', login)['auth']
    with scoped_grant(bao, auth, [reader(epoch)], TTL) as token:
        require(auth.get('renewable') is True, 'Expected renewable reader')
        yield token, login
