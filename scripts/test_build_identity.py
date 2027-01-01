"""Role isolation, bounded handoff, denial and cleanup contracts."""
import unittest
from unittest.mock import patch
import build_identity as work
import cargo_registry_credential as provider

JWT = 'abc.def.sig'
GOOD = {'client_token': 'fixture', 'policies': ['work-registry'], 'token_policies': ['work-registry'],
        'lease_duration': 15}


class IdentityTests(unittest.TestCase):
    def test_identity_profiles_are_dedicated_even_after_custody_expires(self):
        import build_identity_fixture as fixture
        import qualify_build_identity as qualification
        original = work.FIXTURE_INSTANCE
        self.assertTrue(work.identity_fixture(original))
        self.assertTrue(work.identity_fixture(original + '-0123456789ab'))
        for name in ('v0101-services', 'v090-identity', 'ordinary', original + '-',
                     original + '-0123456789a', original + '-0123456789abc',
                     original + '-0123456789ag', original + '-0123456789ab\n', None):
            self.assertFalse(work.identity_fixture(name))
            with patch.object(fixture, 'INSTANCE', name), patch.object(fixture, 'bao') as api:
                with self.assertRaises(RuntimeError):
                    fixture.configure('fixture')
                api.assert_not_called()
            with patch.object(qualification, 'INSTANCE', name), self.assertRaises(RuntimeError):
                qualification.qualify()
            with patch.object(provider, 'INSTANCE', name), patch.object(provider, 'developer_registry') as login:
                with self.assertRaises(SystemExit):
                    provider.main()
                login.assert_not_called()

    def test_exact_purpose_and_github_trust_configuration(self):
        self.assertEqual(work.github_config(), {'oidc_discovery_url': work.GITHUB,
            'bound_issuer': work.GITHUB, 'jwt_supported_algs': ['RS256']})
        for purpose in work.PURPOSES:
            role = work.role(purpose)
            self.assertEqual(role['bound_claims']['event_name'], 'workflow_dispatch')
            self.assertEqual(role['bound_claims']['environment'], 'runasmidja-' + purpose)
            self.assertEqual(role['bound_claims_type'], 'string')
            self.assertEqual(role['bound_claims']['workflow_ref'],
                             f'valkyoth/runasmidja/.github/workflows/{purpose}.yml@refs/heads/main')
            self.assertEqual(role['bound_audiences'], ['urn:runasmidja:' + purpose])
            self.assertTrue(role['token_no_default_policy'])
        with self.assertRaises(ValueError):
            work.role('../other')

    def test_always_revoke_on_consumer_failure(self):
        with patch.object(work, 'bao', side_effect=[{'auth': GOOD}, {}]) as api:
            with self.assertRaisesRegex(RuntimeError, 'consumer'), work.workload('registry', JWT):
                raise RuntimeError('consumer')
            self.assertEqual(api.call_args_list[0].args, ('auth/github-actions/login', {'role': 'registry', 'jwt': JWT}))
            self.assertEqual(api.call_args.args, ('auth/token/revoke-self', {}, 'fixture'))

    def test_refuse_and_revoke_unexpected_grants(self):
        for key, value in [('policies', ['root']), ('lease_duration', 16), ('lease_duration', True),
                           ('token_policies', ['default']), ('identity_policies', ['extra'])]:
            with self.subTest(key=key), patch.object(work, 'bao', side_effect=[{'auth': {**GOOD, key: value}}, {}]) as api:
                with self.assertRaises(RuntimeError), work.workload('registry', JWT):
                    self.fail('unexpected grant')
                self.assertEqual(api.call_args.args, ('auth/token/revoke-self', {}, 'fixture'))

    def test_reject_invalid_assertions_before_network(self):
        for jwt in ('', None, 'a.b.c\n', 'x.' + 'x'*16384 + '.y'):
            with patch.object(work, 'bao') as api, self.assertRaises(ValueError), work.workload('sign', jwt):
                self.fail('unexpected grant')
            api.assert_not_called()

    def test_opaque_bearer_version_and_size(self):
        meta = {'version': 1, 'destroyed': False, 'deletion_time': ''}
        for metadata, secret, valid in ((meta, 'pkg-Token!~', True), (meta, 'x\ny', False),
                (meta, 'x'*4097, False), ({**meta, 'version': True}, 'test', False),
                ({**meta, 'destroyed': True}, 'test', False)):
            with patch.object(work, 'bao', return_value={'data': {'metadata': metadata, 'data': {'credential': secret}}}):
                if valid:
                    self.assertEqual(work.credential('deploy', 'token'), secret)
                else:
                    with self.assertRaises(RuntimeError):
                        work.credential('deploy', 'token')
        with self.assertRaises(ValueError):
            work.credential('sign', 'token')

    def test_signing_input_budget(self):
        for data in (b'', 'wrong', bytes(4097)):
            with self.assertRaises(ValueError):
                work.sign(data, 'token')

    def test_cargo_cannot_select_another_destination_or_write(self):
        good = {'kind': 'get', 'operation': 'read', 'v': 1, 'registry': {'index-url': provider.INDEX}}
        with patch.object(provider, 'developer_registry', return_value='synthetic') as resolve:
            for field, value in [('registry', {'index-url': provider.INDEX + 'x'}), ('kind', 'login'),
                                 ('operation', 'publish'), ('v', True), ('args', ['override'])]:
                self.assertIn('Err', provider.respond({**good, field: value}))
            resolve.assert_not_called()
            self.assertEqual(provider.respond(good)['Ok'], {'kind': 'get', 'token': 'synthetic',
                             'cache': 'never', 'operation_independent': False})
