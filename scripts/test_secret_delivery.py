"""Fixture handoff lifetime, redaction and parent-death cleanup."""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import secret_delivery as secrets


class DeliveryTests(unittest.TestCase):
    def test_scoped_files_unlinked_even_after_failure(self):
        for service, name in [('postgres', 'pg-delivery/postgres.password'), ('valkey', 'cache-delivery/valkey.conf')]:
            with tempfile.TemporaryDirectory() as temp, patch.object(secrets, 'STATE', Path(temp)):
                path = Path(temp) / name
                with self.assertRaisesRegex(RuntimeError, 'interrupt'):
                    with secrets.delivery(service, 'a' * 64):
                        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                        self.assertIn('a' * 64, path.read_text())
                        self.assertEqual(list(path.parent.iterdir()), [path])
                        raise RuntimeError('interrupt')
                self.assertFalse(path.exists())

    def test_drift_and_invalid_input_preserved(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(secrets, 'STATE', Path(temp)):
            directory = Path(temp) / 'pg-delivery'
            directory.mkdir(mode=0o700)
            path = directory / 'postgres.password'
            path.write_text('existing')
            with self.assertRaises(RuntimeError), secrets.delivery('postgres', 'a' * 64):
                self.fail('unexpected delivery')
            self.assertEqual(path.read_text(), 'existing')
            for invalid in ('', 'a' * 65, 'a' * 63 + '\n'):
                with self.assertRaises(ValueError), secrets.delivery('postgres', invalid):
                    self.fail('unexpected delivery')

    def test_no_other_mounted_files_and_bounded_cache_settings(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(secrets, 'STATE', Path(temp)):
            directory = Path(temp) / 'cache-delivery'
            directory.mkdir(mode=0o700)
            other = directory / 'unexpected'
            other.touch()
            with self.assertRaises(RuntimeError), secrets.delivery('valkey', 'a' * 64):
                self.fail('unexpected file exposed')
            other.unlink()
            with secrets.delivery('valkey', 'a' * 64):
                lines = (directory / 'valkey.conf').read_text().splitlines()
                self.assertEqual(lines[:-1], ['bind 0.0.0.0', 'protected-mode yes', 'port 6379',
                    'save ""', 'appendonly no', 'maxmemory 64mb', 'maxmemory-policy allkeys-lru',
                    'user default off'])

    def test_disk_backed_runtime_denied_before_state_creation(self):
        import stack_common
        import stack_files
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temp, patch.object(stack_common, 'RUNTIME', Path(temp)), \
             patch.object(stack_common, 'require_rootless'), patch.object(stack_files, 'STATE', Path(temp) / 'new'), \
             patch.object(stack_files, 'run', return_value=SimpleNamespace(stdout='ext4')):
            with self.assertRaisesRegex(RuntimeError, 'tmpfs'), stack_files.fixture_lock():
                self.fail('disk-backed fixture accepted')
            self.assertFalse((Path(temp) / 'new').exists())

    def test_parent_death_unlinks_delivery(self):
        script = """import signal, sys
from pathlib import Path
import secret_delivery
secret_delivery.STATE = Path(sys.argv[1])
with secret_delivery.delivery('postgres', 'b' * 64):
    print('ready', flush=True)
    signal.pause()
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'pg-delivery/postgres.password'
            with subprocess.Popen([sys.executable, '-c', script, temp], cwd=Path(__file__).parent,
                                  stdout=subprocess.PIPE, start_new_session=True) as process:
                try:
                    import select
                    self.assertTrue(select.select([process.stdout], [], [], 5)[0])
                    self.assertEqual(process.stdout.readline(), b'ready\n')
                    self.assertTrue(path.is_file())
                finally:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
                deadline = time.monotonic() + 5
                while path.exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertFalse(path.exists())
