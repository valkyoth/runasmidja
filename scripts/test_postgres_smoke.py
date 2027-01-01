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
                result(1, stderr='Password: \nERROR:  42501\n'),
                result(2, stderr='FATAL:  password authentication failed for user "runasmidja"'),
                result(2, stderr='FATAL:  password authentication failed for user "postgres"')]

    def run_checks(self, replies):
        with patch.object(pg, 'podman', side_effect=replies) as command:
            pg.qualify('container-id', {'database_password': 'b' * 64,
                                       'postgres_admin_password': 'a' * 64})
            return command.call_args_list

    def test_authenticated_transaction_and_password_delivery(self):
        calls = self.run_checks(self.responses())
        args, kwargs = calls[1]
        self.assertIn('container-id', args)
        self.assertNotIn('b' * 64, args)
        self.assertEqual(kwargs['data'], 'b' * 64 + '\n')
        self.assertEqual([args[i + 1] for i, arg in enumerate(args) if arg == '-c'],
                         list(pg.TRANSACTION))

    def test_all_logins_use_direct_psql_without_secret_environment(self):
        for args, kwargs in self.run_checks(self.responses()):
            self.assertEqual(args[:9], ('exec', '-i', '--env', 'LC_ALL=C', 'container-id',
                                        'psql', '-X', '-W', '-qAt'))
            self.assertEqual(set(kwargs), {'data', 'allowed', 'timeout'})
            self.assertNotIn(kwargs['data'].strip(), ' '.join(args))
            self.assertNotIn('PGPASSWORD', ' '.join(args))

    def test_invalid_login_rejected_before_execution(self):
        with patch.object(pg, 'podman') as command:
            for role, password in [('other', 'a' * 64), ('postgres', 'a' * 65),
                                   ('runasmidja', 'a' * 63 + '\n')]:
                with self.assertRaisesRegex(ValueError, '^Invalid fixture login$'):
                    pg.session('container-id', role, password, ('SELECT current_user',))
            command.assert_not_called()

    def test_version_role_privileges_and_row_witnesses_are_mandatory(self):
        for change in [('19.0', '19beta4'), ('runasmidja|', 'postgres|'),
                       ('\nt\n', '\nf\n'), ('\n1\n0', '\n0\n0'), ('\n1\n0', '\n1\n1')]:
            replies = self.responses()
            replies[1].stdout = replies[1].stdout.replace(*change)
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                self.run_checks(replies)

    def test_unrelated_failures_cannot_pass_as_authorization_denials(self):
        for index, replacement in [(2, result(0)), (2, result(1, stderr='syntax error')),
                                   (3, result(0)), (3, result(2, stderr='connection refused')),
                                   (4, result(0)), (4, result(2, stderr='password authentication failed for user "runasmidja"'))]:
            replies = self.responses()
            replies[index] = replacement
            with self.subTest(index=index), self.assertRaises(RuntimeError):
                self.run_checks(replies)

    def test_fixed_read_only_authentication_policy_and_verifier_format(self):
        rules = ('/etc/runasmidja-pg-hba.conf\nscram-sha-256\nlocal|{all}|{postgres}||peer|t\n'
                 'host|{runasmidja}|{postgres,runasmidja}|all|scram-sha-256|t\n')
        with patch.object(pg, 'podman', return_value=result(0, rules)) as run:
            pg.verify_authentication('owned')
            self.assertIn('SHOW hba_file', run.call_args.args)
            self.assertIn('SHOW password_encryption', run.call_args.args)
            self.assertIn('pg_hba_file_rules', run.call_args.args[-1])
            for old, new in (('/etc/', '/data/'), ('scram-sha-256', 'md5'), ('peer', 'trust'),
                             ('{runasmidja}', '{all}'), ('|t', '|f'), ('|t\n', '|t\nextra\n')):
                run.return_value = result(0, rules.replace(old, new))
                with self.subTest(change=(old, new)), self.assertRaises(RuntimeError):
                    pg.verify_authentication('owned')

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
