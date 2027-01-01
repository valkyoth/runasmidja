"""Cross-command PostgreSQL cache and local tool installation regressions."""
import fcntl
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import build_postgres_image as builder
import image_gate
import install_image_tools as installer
import postgres_image
from openbao_lock import artifact_lock


class PostgresCacheTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for module in (builder, postgres_image):
            stack.enter_context(patch.object(module, 'STATE', self.root))
        stack.enter_context(patch.object(builder, 'require_rootless'))
        stack.enter_context(patch.object(postgres_image, 'validate_image', return_value=self.root / 'image.tar'))

    def check_held(self, *, exclusive):
        with (self.root / 'artifact.lock').open() as other:
            with self.assertRaises(BlockingIOError):
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if exclusive:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(other, fcntl.LOCK_SH | fcntl.LOCK_NB)
            else:
                fcntl.flock(other, fcntl.LOCK_SH | fcntl.LOCK_NB)

    def test_build_rechecks_receipt_after_waiting_for_other_publisher(self):
        entered = threading.Event()
        release = threading.Event()

        def publish():
            self.check_held(exclusive=True)
            entered.set()
            if not release.wait(5):
                raise RuntimeError('Test release deadline')
            receipt = self.root / 'receipt.json'
            receipt.write_text(json.dumps({'image': 'fixture'}))
            receipt.chmod(0o600)

        with patch.object(builder, '_build_locked', side_effect=publish) as build, \
             ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(postgres_image.ensure_image)
            try:
                self.assertTrue(entered.wait(5))
                other = pool.submit(builder.build, if_missing=True)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=5), 'fixture')
            self.assertEqual(other.result(timeout=5), 'fixture')
            self.assertEqual(postgres_image.ensure_image(), 'fixture')
            build.assert_called_once()

    def test_scanner_holds_shared_lock_even_on_failure(self):
        images = {name: rule['image'] for name, rule in json.loads(
            (image_gate.ROOT / 'deploy/podman/image-policy.json').read_text()).items()
            if name in ('postgres', 'openbao', 'valkey')}
        def failed_scan(service, *args, **kwargs):
            if service == 'postgres':
                self.check_held(exclusive=False)
                raise RuntimeError('test scan failure')
            return True, 0
        with patch.object(image_gate, 'provenance'), patch.object(image_gate, 'tool'), \
             patch.object(image_gate, 'EVIDENCE', self.root), patch('openbao_image.admission_policy', side_effect=lambda _, p: p), \
             patch.object(image_gate, 'scan', side_effect=failed_scan), self.assertRaisesRegex(RuntimeError, 'test scan'):
            image_gate.verify_images(images)
        with artifact_lock(self.root, exclusive=True):
            self.check_held(exclusive=True)

    def test_untrusted_or_symlinked_build_cache_fails_before_download(self):
        for state in (self.root / 'link', self.root / 'shared'):
            if state.name == 'link':
                state.symlink_to(self.root)
            else:
                state.mkdir()
                state.chmod(0o755)
            with self.subTest(state=state.name), patch.object(builder, 'STATE', state), \
                 patch.object(builder, '_build_locked') as build:
                with self.assertRaises((OSError, RuntimeError)):
                    builder.build()
                build.assert_not_called()


class ToolInstallTests(unittest.TestCase):
    def test_failed_verification_preserves_old_binaries(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(installer, 'TOOLS', Path(folder)):
            for name in ('cosign', 'trivy'):
                (Path(folder) / name).write_bytes(b'old')
            with patch.object(installer, 'download', return_value=b'unverified'), \
                 patch.object(installer, 'run_bounded', side_effect=RuntimeError('test rejection')), \
                 self.assertRaisesRegex(RuntimeError, 'test rejection'):
                installer.install()
            for name in ('cosign', 'trivy'):
                self.assertEqual((Path(folder) / name).read_bytes(), b'old')

    def test_atomic_install_never_writes_through_destination_links(self):
        def stage(path, _pins):
            for name in ('cosign', 'trivy'):
                (path / name).write_bytes(b'verified')
        with tempfile.TemporaryDirectory() as folder, patch.object(installer, 'TOOLS', Path(folder)), \
             patch.object(installer, 'stage', side_effect=stage):
            target = Path(folder) / 'unrelated'
            target.write_bytes(b'original')
            (Path(folder) / 'cosign').symlink_to(target)
            installer.install()
            self.assertEqual(target.read_bytes(), b'original')
            self.assertEqual((Path(folder) / 'cosign').read_bytes(), b'verified')

    def test_tool_directory_must_be_owned_and_nonwritable_by_others(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(installer, 'TOOLS', Path(folder)), \
             patch.object(installer, 'stage') as stage:
            Path(folder).chmod(0o770)
            with self.assertRaises(RuntimeError):
                installer.install()
            stage.assert_not_called()

    def test_cross_repository_index_or_mutable_tags_never_reach_tools(self):
        policy = json.loads((image_gate.ROOT / 'deploy/podman/image-policy.json').read_text())
        rule = policy['valkey']
        for index in (rule['index'].replace('/valkey@', '/other@'), 'cgr.dev/chainguard/valkey:latest',
                      rule['index'] + '0'):
            with patch.object(image_gate, 'run_bounded') as command:
                with self.assertRaises(RuntimeError):
                    image_gate.provenance('valkey', rule['image'],
                                          {**policy, 'valkey': {**rule, 'index': index}}, 'cosign')
                command.assert_not_called()
