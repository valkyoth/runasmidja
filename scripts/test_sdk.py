"""No account, SDK build, network or actual credential required."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import qualify_sdk as sdk


class ProtocolTests(unittest.TestCase):
    def test_bounded_private_encoding(self):
        self.assertEqual(sdk.handoff(b'abc', 'xyz'), b'\0\3abc\0\3xyz')
        self.assertEqual(len(sdk.handoff(b'c' * 8192, 'x' * 4096)), 12292)
        for anchor, token in [(b'', 'test'), (b'x' * 8193, 't'), (b'x', ''), (b'x', 'x' * 4097),
                              (b'x', 'secret\n'), (b'x', '\0'), (b'x', 'secret secret'), (b'x', 'ë')]:
            with self.assertRaises(RuntimeError):
                sdk.handoff(anchor, token)

    def test_child_only_receives_stdin_and_no_diagnostics(self):
        marker = b'test-private-canary'
        with patch.object(sdk, 'run_bounded') as command:
            for status, out, err in [(0, marker, b''), (4, b'', marker), (5, b'', b'')]:
                command.return_value = SimpleNamespace(returncode=status, stdout=out, stderr=err)
                with self.assertRaises(RuntimeError) as failure:
                    sdk.child(marker, 0)
                self.assertNotIn('canary', str(failure.exception))
                self.assertNotIn('canary', str(command.call_args.args))
                options = command.call_args.kwargs
                self.assertEqual(options['data'], marker)
                self.assertEqual(options['env'], {})
                self.assertEqual(options['timeout'], 10)

    def test_unrelated_or_premature_denial_is_not_a_witness(self):
        with patch.object(sdk, 'identity') as grants, patch.object(sdk, 'child') as child, \
             patch.object(sdk, 'require_denied'):
            grants.return_value.__enter__.return_value = 'canary'
            child.side_effect = sdk.BaoError(403)
            with self.assertRaises(sdk.BaoError):
                sdk.real_grant(b'a', b'b')
            child.side_effect = None
            grants.return_value.__exit__.side_effect = sdk.BaoError(503)
            with self.assertRaises(sdk.BaoError):
                sdk.real_grant(b'a', b'b')
            grants.return_value.__exit__.side_effect = sdk.BaoError(403)
            sdk.real_grant(b'a', b'b')
