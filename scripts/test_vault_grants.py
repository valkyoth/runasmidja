"""Private vault and credential-provider boundaries. No network or real secrets."""
import json
import os
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, call

import stack_common as common
import stack_smoke as smoke
import stack_vault as vault
import valkey_probe_wire

LOGIN = {'role_id': 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',
         'secret_id': '11111111-2222-3333-4444-555555555555'}


class VaultGrantTests(unittest.TestCase):
    def test_explicit_anchor_no_key_logging_or_ambient_trust(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'tls.log'
            with patch.dict(os.environ, {'SSLKEYLOGFILE': str(log)}), \
                 patch.object(common.urllib.request, 'build_opener') as opener:
                with self.assertRaisesRegex(ValueError, 'TLS key logging'):
                    common.bao('sys/init')
                opener.assert_not_called()
                self.assertEqual(os.environ['SSLKEYLOGFILE'], str(log))
            with patch.dict(os.environ, {'SSL_CERT_FILE': 'invalid'}), \
                 patch.object(common, 'read_private', return_value='fixture') as read, \
                 patch.object(ssl.SSLContext, 'load_verify_locations') as load:
                os.environ.pop('SSLKEYLOGFILE', None)
                context = common.vault_tls()
            read.assert_called_once_with(common.STATE / 'bao.crt')
            load.assert_called_once_with(cadata='fixture')
            self.assertFalse(log.exists())
            self.assertIsNone(context.keylog_filename)
            self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_3)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.verify_flags & ssl.VERIFY_X509_STRICT)
            self.assertTrue(context.check_hostname)
            self.assertFalse(context.hostname_checks_common_name)
            self.assertEqual(context.get_ca_certs(), [])

    def test_invalid_json_does_not_disclose_or_shadow_fields(self):
        for raw in ('{"token":"sentinel","token":"ok"}', '{"nested":{"v":1,"v":2}}',
                    '{"v":NaN}', '{"v":Infinity}', '{"v":1e9999}', r'{"v":"\ud800"}',
                    '{"v":1}'.encode('utf-16'), b'\xffsentinel', '[' * 8192):
            with self.assertRaises(RuntimeError) as failure:
                common.checked_json(raw)
            self.assertNotIn('sentinel', str(failure.exception))

    def test_missing_or_untyped_vault_status_blocks_destructive_transitions(self):
        for key in ('initialized', 'sealed'):
            for data in ({}, {key: 0}, {key: 1}, {key: 'false'}, {key: None}, []):
                with patch.object(vault, 'bao', return_value=data) as api, self.assertRaises(RuntimeError):
                    vault.vault_flag('sys/init', key)
                api.assert_called_once_with('sys/init')

    def test_invalid_bootstrap_token_cannot_skip_revocation(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(vault, 'STATE', Path(directory)), \
             patch.object(vault, 'wait_for'), patch.object(vault, 'configure') as configure:
            common.private(Path(directory) / 'recovery.json', '{}')
            path = Path(directory) / 'bootstrap.json'
            for data in ('{}', '{"root_token":""}', '{"root_token":false}', '{"root_token":"bad token"}',
                         '{"root_token":"ok","root_token":"new"}'):
                common.replace_private(path, data)
                with patch.object(vault, 'bao', side_effect=[
                        {'initialized': True}, {'sealed': False}, {'sealed': False}]), \
                     self.assertRaises(RuntimeError):
                    vault.bootstrap()
                configure.assert_not_called()
                self.assertEqual(common.read_private(path), data)

    def test_unknown_role_and_invalid_custody_cannot_be_submitted(self):
        with patch.object(vault, 'read_private') as read, patch.object(vault, 'bao') as api:
            for role in ('root', '../runtime', 'provision/../../other', 'developer\n'):
                with self.assertRaises(ValueError), vault.identity(role):
                    self.fail('unexpected login')
            read.assert_not_called()
            for data in ([], {}, {**LOGIN, 'secret_id': True}, {**LOGIN, 'other': 'x'},
                         {**LOGIN, 'role_id': LOGIN['role_id'] + '\n'}, {**LOGIN, 'secret_id': 'x' * 4097}):
                read.return_value = json.dumps(data)
                with self.assertRaises(RuntimeError), vault.identity('runtime'):
                    self.fail('invalid login')
            api.assert_not_called()

    def test_reject_drift_and_revoke_for_each_approle(self):
        for role, (policies, maximum) in vault.APPROLES.items():
            auth = {'client_token': 'fixture', 'policies': policies, 'token_policies': policies,
                    'lease_duration': maximum}
            for drift in ({}, {'policies': ['default']}, {'token_policies': policies + ['root']},
                          {'identity_policies': ['extra']}, {'identity_policies': False},
                          {'lease_duration': 0}, {'lease_duration': True}, {'lease_duration': maximum + 1}):
                with self.subTest(role=role, drift=drift), patch.object(vault, 'read_private', return_value=json.dumps(LOGIN)), \
                     patch.object(vault, 'bao', side_effect=[{'auth': {**auth, **drift}}, {}]) as api:
                    if drift:
                        with self.assertRaises(RuntimeError), vault.identity(role):
                            self.fail('unexpected grant')
                    else:
                        with vault.identity(role) as token:
                            self.assertEqual(token, 'fixture')
                    self.assertEqual(api.call_args_list, [call('auth/approle/login', LOGIN),
                                                          call('auth/token/revoke-self', {}, 'fixture')])

    def test_do_not_send_malformed_token_as_header(self):
        for token in (None, '', 'secret\nsource', 'x' * 4097, True, '\u00e6'):
            with patch.object(vault, 'bao') as api, self.assertRaises(RuntimeError), \
                 vault.scoped_grant(api, {'client_token': token}, [], 15):
                self.fail('unexpected grant')
            api.assert_not_called()

    def test_explicit_live_metadata_and_distinct_credentials(self):
        values = {k: str(i) * 64 for i, k in enumerate(vault.KEYS)}
        meta = {'version': 1, 'destroyed': False, 'deletion_time': ''}
        for metadata in ({k: v for k, v in meta.items() if k != key} for key in meta):
            with patch.object(vault, 'bao', return_value={'data': {'metadata': metadata, 'data': values}}), \
                 self.assertRaises(RuntimeError):
                vault.read_version('provisioning', 'token', vault.KEYS)
        with self.assertRaises(RuntimeError):
            vault.checked_values({**values, 'database_password': values['postgres_admin_password']}, vault.KEYS)

    def test_denial_needs_typed_403(self):
        for error in (RuntimeError('connection failed (403)'), common.BaoError(404), common.BaoError(500), None):
            with patch.object(smoke, 'bao', side_effect=error), self.assertRaises(RuntimeError):
                smoke.require_denied('sys/mounts', None, 'fixture')
        with patch.object(smoke, 'bao', side_effect=common.BaoError(403)):
            smoke.require_denied('sys/mounts', None, 'fixture')

    def test_cache_auth_uses_one_bounded_connection_and_always_closes(self):
        for auth in (b'+OK', b'-ERR', RuntimeError('invalid reply')):
            with patch.object(vault, 'runtime_values', return_value={'valkey_password': 'fixture'}), \
                 patch.object(valkey_probe_wire, 'CacheProbe') as connection:
                client = connection.return_value
                client.request.side_effect = [auth, b'+PONG']
                if auth == b'+OK':
                    self.assertEqual(common.valkey('PING'), b'+PONG')
                else:
                    with self.assertRaises(RuntimeError):
                        common.valkey('PING')
                    self.assertEqual(client.request.call_count, 1)
                connection.assert_called_once_with(budget=5)
                client.close.assert_called_once()
