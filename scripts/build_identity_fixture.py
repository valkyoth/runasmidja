"""Install synthetic credentials only in the dedicated disposable identity fixture."""
import json

from stack_common import INSTANCE, STATE, BaoError, bao, private
from stack_vault import REVOKE, create_once, read_version
from build_identity import identity_fixture, FIXTURE_ISSUER, PURPOSES, TTL, role


def policy(name, path, capability, root):
    text = REVOKE + f'path "{path}" {{ capabilities = ["{capability}"] }}'
    bao('sys/policies/acl/' + name, {'policy': text}, root, 'PUT')


def approle(name, policies, root):
    prefix = 'auth/approle/role/' + name
    bao(prefix, {'token_policies': policies, 'token_ttl': TTL, 'token_explicit_max_ttl': TTL,
                 'secret_id_ttl': '24h', 'token_no_default_policy': True}, root)
    path = STATE / (name + '-role.json')
    if not path.exists():
        credentials = {'role_id': bao(prefix + '/role-id', token=root)['data']['role_id'],
                       'secret_id': bao(prefix + '/secret-id', {}, root)['data']['secret_id']}
        private(path, json.dumps(credentials))


def configure(root):
    if not identity_fixture(INSTANCE):
        raise RuntimeError('Private identity fixture required')
    mounts = bao('sys/mounts', token=root)['data']
    if 'transit/' not in mounts:
        bao('sys/mounts/transit', {'type': 'transit'}, root)
    for name, kind in [('release', 'ed25519'), ('fixture-issuer', 'rsa-2048')]:
        bao('transit/keys/' + name, {'type': kind, 'exportable': False}, root)
        key = bao('transit/keys/' + name, token=root)['data']
        if key['type'] != kind or key['exportable'] or key['allow_plaintext_backup']:
            raise RuntimeError('Unexpected Transit key configuration')
        if name == 'fixture-issuer':
            public = key['keys']['1']['public_key']
    if 'fixture-actions/' not in bao('sys/auth', token=root)['data']:
        bao('sys/auth/fixture-actions', {'type': 'jwt'}, root)
    bao('auth/fixture-actions/config', {'jwt_validation_pubkeys': [public],
        'bound_issuer': FIXTURE_ISSUER, 'jwt_supported_algs': ['RS256']}, root)
    for purpose in PURPOSES:
        if purpose == 'sign':
            policy('work-sign', 'transit/sign/release', 'update', root)
        else:
            name = 'work-' + purpose
            try:
                read_version(name, root, ('credential',))
            except BaoError as error:
                if error.status != 404:
                    raise
                value = bao('sys/tools/random', {'bytes': 32, 'format': 'hex'}, root)['data']['random_bytes']
                create_once(name, {'credential': value}, root)
            policy(name, 'runasmidja/data/' + name, 'read', root)
        bao('auth/fixture-actions/role/' + purpose, role(purpose), root)
    policy('fixture-issuer', 'transit/sign/fixture-issuer', 'update', root)
    policy('fixture-verify', 'transit/verify/release', 'update', root)
    approle('fixture-issuer', ['fixture-issuer', 'fixture-verify'], root)
    approle('developer', ['work-registry'], root)
