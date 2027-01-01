"""One-use service tests must verify the exact object and cause of each denial."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock, call

import qualification_bounds as bounds
import qualification_container as containers
import qualification_postgres as pg
import stack_qualification as stack
from process_limits import OutputLimitExceeded

CONTAINER = 'b' * 64
IMAGE = 'a' * 64
INFO = {'Id': CONTAINER, 'Image': IMAGE, 'Config': {'Labels': {containers.LABEL: 'owner'}}}


def output(text='', code=0, error=''):
    return SimpleNamespace(stdout=text, returncode=code, stderr=error)


class QualificationTests(unittest.TestCase):
    def test_cleanup_rechecks_label_identity_and_image(self):
        for changed in ([], [INFO, INFO], [{**INFO, 'Id': 'c' * 64}], [{**INFO, 'Image': 'c' * 64}],
                        [{**INFO, 'Config': {'Labels': {}}}], [INFO]):
            replies = [output(IMAGE), output(CONTAINER), output(json.dumps([INFO])), output(json.dumps(changed)), output()]
            with patch.object(containers, 'podman', side_effect=replies) as run, self.assertRaises(RuntimeError):
                with containers.temporary_container('name', 'owner', 'image', []) as (container, _):
                    self.assertEqual(container, CONTAINER)
                    raise RuntimeError('simulated workload failure')
            self.assertEqual([c for c in run.call_args_list if c.args[0] == 'rm'],
                             [call('rm', '-f', CONTAINER)] if changed == [INFO] else [])
            self.assertIn(call('container', 'inspect', CONTAINER), run.call_args_list)

    def test_invalid_engine_id_cannot_become_a_name_or_option(self):
        for value in ('name', '--all', '', 'c' * 63, 'c' * 65):
            for replies in ([output(IMAGE), output(value)], [output(value)]):
                with patch.object(containers, 'podman', side_effect=replies) as run, self.assertRaises(RuntimeError):
                    with containers.temporary_container('name', 'owner', 'image', []):
                        self.fail('unexpected qualification')
                self.assertEqual(run.call_count, len(replies))

    def test_log_witness_requires_success_content_size_and_specific_capture_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'log'
            marker = 'x' * 200 + 'bounds-complete'
            for size, data, final, ok in [
                    (200, marker, OutputLimitExceeded(), True), (200, marker, RuntimeError('not running'), False),
                    (200, marker, output(), False), (200, 'x' * 200, OutputLimitExceeded(), False),
                    (200, 'bounds-complete', OutputLimitExceeded(), False), (0, marker, OutputLimitExceeded(), False),
                    (1048576 + 65537, marker, OutputLimitExceeded(), False)]:
                with log.open('wb') as stream:
                    stream.truncate(size)
                with patch.object(bounds, 'podman', side_effect=[output(), output(data), final]):
                    if ok:
                        bounds.check_logs(CONTAINER, log)
                    else:
                        with self.assertRaises(RuntimeError):
                            bounds.check_logs(CONTAINER, log)

    def test_temporary_audit_requires_real_enospc_at_the_expected_capacity(self):
        for blocks, code, error, size, ok in [
                ('16384', 1, 'No space left on device', '16777216', True),
                ('16384', 1, 'Permission denied', '16777216', False),
                ('16384', 0, 'No space left on device', '16777216', False),
                ('16384', 1, 'No space left on device', '0', False),
                ('20000', 1, 'No space left on device', '16777216', False)]:
            with patch.object(bounds, 'podman', side_effect=[
                    output(blocks), output(code=code, error=error), output(size), output()]):
                if ok:
                    bounds.check_capacity(CONTAINER)
                else:
                    with self.assertRaises(RuntimeError):
                        bounds.check_capacity(CONTAINER)

    def test_ownership_denial_is_not_a_generic_runtime_error(self):
        stack.require_collision(Mock(side_effect=stack.UnownedFixture()))
        for result in (None, RuntimeError('unavailable engine')):
            with self.assertRaises(RuntimeError):
                stack.require_collision(Mock(side_effect=result))

    def test_pg_denial_needs_correct_stderr_and_both_exit_codes(self):
        expected = 'Host authentication refused'
        for status, exit_code, message, ok in [(1, 1, expected, True), (1, 1, 'prefix ' + expected, False),
                (1, 1, 'permission denied', False), (125, 1, expected, False), (1, 0, expected, False)]:
            inspect = lambda: {'State': {'ExitCode': exit_code}}
            with tempfile.TemporaryDirectory() as folder, patch.object(pg, 'temporary_container') as temporary, \
                 patch.object(pg, 'podman', return_value=output(expected, status, message)) as run:
                temporary.return_value.__enter__.return_value = (CONTAINER, inspect)
                args = ('image', Path(folder), 'trust-auth', expected)
                if ok:
                    pg.denied(*args)
                else:
                    with self.assertRaises(RuntimeError):
                        pg.denied(*args)
                self.assertEqual(run.call_args.args, ('start', '-a', CONTAINER))

    def test_fixed_size_postgres_control_record_rejects_special_files_and_extra_bytes(self):
        entrypoint = Path(__file__).resolve().parents[1] / 'deploy/podman/postgres/entrypoint.sh'
        helpers, marker, _ = entrypoint.read_text().partition('[ "$(id -u)"')
        self.assertTrue(marker)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'control'
            for data, accepted in [(b'19\n', True), (b'18\n', False), (b'19', False), (b'19\n\n', False),
                                   (b'19\0', False), (b'19\n' + b'x' * 65536, False), (None, False)]:
                if data is None:
                    path.unlink()
                    os.mkfifo(path)
                else:
                    path.write_bytes(data)
                result = subprocess.run(['sh', '-c', helpers + 'exact_record "$1" 19', 'test', str(path)],
                                        timeout=2, capture_output=True)
                self.assertEqual(result.returncode, 0 if accepted else 1)
