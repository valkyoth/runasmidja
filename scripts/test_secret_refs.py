"""Independent grant clock, handoff framing and refusal witnesses."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch, call

import qualify_secret_refs as verify
import stack_vault as vault


class ReferenceTests(unittest.TestCase):
    def test_issue_time_precedes_login_and_expired_identity_is_cleaned(self):
        credentials = {'role_id': 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',
                       'secret_id': '11111111-2222-3333-4444-555555555555'}
        auth = {'client_token': 'fixture', 'policies': ['work-registry'],
                'token_policies': ['work-registry'], 'lease_duration': 1}
        for received in (100, 1_000_000_100, 1_000_000_101):
            with patch.object(vault, 'read_private', return_value=json.dumps(credentials)), \
                 patch.object(vault.time, 'monotonic_ns', side_effect=[100, received]), \
                 patch.object(vault, 'bao', side_effect=[{'auth': auth}, {}]) as api:
                if received == 100:
                    with vault.timed_identity('developer') as actual:
                        self.assertEqual(actual, ('fixture', 1_000_000_100))
                else:
                    with self.assertRaises(RuntimeError), vault.timed_identity('developer'):
                        self.fail('Late identity')
                self.assertEqual(api.call_args_list, [call('auth/approle/login', credentials),
                                                      call('auth/token/revoke-self', {}, 'fixture')])

    def test_positive_submillisecond_budget_does_not_round_up(self):
        with patch.object(verify.time, 'monotonic_ns', return_value=100):
            for deadline in (0, 100, 1_000_099):
                with self.assertRaises(RuntimeError):
                    verify.remaining(deadline)
            self.assertEqual(verify.remaining(1_000_100), 1)
            self.assertEqual(verify.remaining(20_000_000_100), 10000)

    def test_invalid_expected_value_and_ipc_limits(self):
        for invalid in ('', '1' * 63, 'F' * 64, 'x' * 64, 'a' * 64 + '\n', None):
            with self.assertRaises(RuntimeError):
                verify.frame(b't', 'token', invalid, 1)
        payload = verify.frame(b'a' * 8192, 'x' * 4096, '0' * 64, 1)
        self.assertEqual(len(payload), 12370)
        response = SimpleNamespace(returncode=0, stdout=b'', stderr=b'')
        with patch.object(verify, 'run_bounded', return_value=response) as command:
            verify.verify(payload, 0)
            self.assertEqual(command.call_args.args, (str(verify.VERIFY), '18200'))
            self.assertEqual(command.call_args.kwargs['data'], payload)
            self.assertEqual(command.call_args.kwargs['env'], {})

    def test_late_noisy_or_misdirected_success_does_not_qualify(self):
        for out, err, status in [(b'private', b'', 0), (b'', b'private', 0), (b'', b'', 3)]:
            response = SimpleNamespace(returncode=status, stdout=out, stderr=err)
            with patch.object(verify, 'run_bounded', return_value=response), self.assertRaises(RuntimeError) as failure:
                verify.verify(b'private', 0)
            self.assertNotIn('private', str(failure.exception))
        response = SimpleNamespace(returncode=0, stdout=b'', stderr=b'')
        with patch.object(verify, 'run_bounded', return_value=response) as command, \
             patch.object(verify.time, 'monotonic_ns', side_effect=[0, 1_000_000_000]), \
             self.assertRaisesRegex(RuntimeError, 'expired'):
            verify.verify(b'private', 0, deadline=1_000_000_000)
        self.assertEqual(command.call_args.kwargs['timeout'], 1)
