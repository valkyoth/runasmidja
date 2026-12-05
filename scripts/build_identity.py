"""Private build and release grants. The caller owns the trusted consumer."""
import base64
import json
import re
from contextlib import contextmanager

from stack_common import bao
from stack_vault import identity

REPOSITORY = 'valkyoth/runasmidja'
REF = 'refs/heads/main'
PURPOSES = ('registry', 'publish', 'sign', 'deploy')
GITHUB = 'https://token.actions.githubusercontent.com'
FIXTURE_ISSUER = 'https://issuer.runasmidja.invalid'
FIXTURE_INSTANCE = 'v090-identity'
TTL = 15


def role(purpose):
    if purpose not in PURPOSES:
        raise ValueError('Unknown build or release purpose')
    environment = 'runasmidja-' + purpose
    claims = {'repository': REPOSITORY, 'repository_id': '1402399654',
              'repository_owner_id': '281867512', 'ref': REF, 'ref_type': 'branch',
              'environment': environment, 'event_name': 'workflow_dispatch',
              'workflow_ref': f'{REPOSITORY}/.github/workflows/{purpose}.yml@{REF}'}
    return {'role_type': 'jwt', 'user_claim': 'sub', 'bound_claims_type': 'string',
            'bound_subject': f'repo:valkyoth@281867512/runasmidja@1402399654:environment:{environment}',
            'bound_audiences': ['urn:runasmidja:' + purpose], 'bound_claims': claims,
            'clock_skew_leeway': -1, 'expiration_leeway': -1, 'not_before_leeway': -1,
            'token_policies': ['work-' + purpose], 'token_no_default_policy': True,
            'token_ttl': TTL, 'token_explicit_max_ttl': TTL}


@contextmanager
def workload(purpose, assertion, *, fixture=False):
    role(purpose)
    if not isinstance(assertion, str) or len(assertion) > 16384 or not re.fullmatch(
            r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', assertion):
        raise ValueError('Invalid workload assertion')
    mount = 'fixture-actions' if fixture else 'github-actions'
    auth = bao(f'auth/{mount}/login', {'role': purpose, 'jwt': assertion})['auth']
    token = auth['client_token']
    try:
        if (auth.get('policies') != ['work-' + purpose] or auth.get('token_policies') != ['work-' + purpose]
                or auth.get('identity_policies') or
                type(auth.get('lease_duration')) is not int or not 0 < auth['lease_duration'] <= TTL):
            raise RuntimeError('Unexpected workload grant')
        yield token
    finally:
        bao('auth/token/revoke-self', {}, token)


def credential(purpose, token):
    if purpose not in ('registry', 'publish', 'deploy'):
        raise ValueError('Unknown bearer credential')
    record = bao('runasmidja/data/work-' + purpose, token=token)['data']
    meta = record['metadata']
    data = record['data']
    if (type(meta.get('version')) is not int or meta['version'] != 1
            or meta.get('destroyed') is not False or meta.get('deletion_time') != ''
            or not isinstance(data, dict) or set(data) != {'credential'}
            or not isinstance(data['credential'], str)
            or not re.fullmatch(r'[!-~]{1,4096}', data['credential'])):
        raise RuntimeError('Invalid build credential record')
    return data['credential']


def developer_registry():
    with identity('developer') as token:
        return credential('registry', token)


def sign(payload, token):
    if not isinstance(payload, bytes) or not 1 <= len(payload) <= 4096:
        raise ValueError('Invalid release signing input')
    encoded = base64.b64encode(payload).decode('ascii')
    return bao('transit/sign/release', {'input': encoded}, token)['data']['signature']


def github_config():
    return {'oidc_discovery_url': GITHUB, 'bound_issuer': GITHUB, 'jwt_supported_algs': ['RS256']}


if __name__ == '__main__':
    # Public configuration for operator review. No HTTP calls or secrets.
    print(json.dumps({'mount': 'github-actions', 'config': github_config(),
                      'roles': {purpose: role(purpose) for purpose in PURPOSES}}, indent=2))
