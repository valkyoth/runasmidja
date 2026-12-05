"""Specific server evidence is required for every PostgreSQL fixture claim."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import postgres_smoke as pg


def result(code, stdout='', stderr=''):
    return SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)


class PostgresSmokeTests(unittest.TestCase):
    def responses(self):
        return [result(0, 'postgres\n'), result(0, 'runasmidja|runasmidja|19.0\nt\n1\n0\n'),
                result(1, stderr='ERROR:  42501\n'),
                result(2, stderr='FATAL:  password authentication failed for user "runasmidja"')]

    def run_checks(self, replies):
        with patch.object(pg, 'podman', side_effect=replies) as command:
            pg.qualify('container-id', {'database_password': 'runtime-fixture',
                                       'postgres_admin_password': 'admin-fixture'})
            return command.call_args_list

    def test_authenticated_transaction_and_password_delivery(self):
        calls = self.run_checks(self.responses())
        args, kwargs = calls[1]
        self.assertIn('container-id', args)
        self.assertNotIn('runtime-fixture', args)
        self.assertEqual(kwargs['data'], 'runtime-fixture\n')
        self.assertEqual([args[i + 1] for i, arg in enumerate(args) if arg == '-c'][1:],
                         list(pg.TRANSACTION))

    def test_version_role_privileges_and_row_witnesses_are_mandatory(self):
        for change in [('19.0', '19beta4'), ('runasmidja|', 'postgres|'),
                       ('\nt\n', '\nf\n'), ('\n1\n0', '\n0\n0'), ('\n1\n0', '\n1\n1')]:
            replies = self.responses()
            replies[1].stdout = replies[1].stdout.replace(*change)
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                self.run_checks(replies)

    def test_unrelated_failures_cannot_pass_as_authorization_denials(self):
        for index, replacement in [(2, result(0)), (2, result(1, stderr='syntax error')),
                                   (3, result(0)), (3, result(2, stderr='connection refused'))]:
            replies = self.responses()
            replies[index] = replacement
            with self.subTest(index=index), self.assertRaises(RuntimeError):
                self.run_checks(replies)

    def test_only_expected_loopback_publication_passes(self):
        line = '5432/tcp -> 127.0.0.1:15432'
        with patch.object(pg, 'podman', return_value=result(0, line + '\n')) as inspect:
            pg.verify_publication('container-id')
            inspect.assert_called_once_with('port', 'container-id')
            for other in ['', line.replace('127.0.0.1', '0.0.0.0'), line + '\n' + line,
                          line.replace('15432', '25432')]:
                inspect.return_value = result(0, other)
                with self.subTest(other=other), self.assertRaises(RuntimeError):
                    pg.verify_publication('container-id')
