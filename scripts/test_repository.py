"""Adversarial fixtures for repository gate enforcement."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from check_repository import check
from sbom_privacy import PUBLIC_SERVICES

class RepositoryTests(unittest.TestCase):
    def canonical_inventories(self, root):
        images = root / 'sbom/images'
        images.mkdir(parents=True)
        for service in PUBLIC_SERVICES:
            (images / f'{service}.cdx.json').write_text(json.dumps(
                {'bomFormat': 'CycloneDX', 'specVersion': '1.7', 'components': [{'type': 'library', 'name': 'fixture'}], 'metadata': {'component': {'name': f'runasmidja/{service}@image'}}}))

    def test_module_scripts_have_the_same_code_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.canonical_inventories(root)
            for name in ('worker.mjs', 'tool.cjs'):
                (root / name).write_text('// script\n' * 501)
            self.assertEqual(len(check(root)), 2)

    def test_container_recipes_have_the_same_code_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.canonical_inventories(root)
            for name in ('Containerfile', 'Dockerfile'):
                (root / name).write_text('# recipe\n' * 501)
            self.assertEqual(len(check(root)), 2)

    def test_checkout_parent_and_nested_source_names_never_disable_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ('work', 'target', '.local', '.cargo-deny-advisory-dbs', '__pycache__'):
                with self.subTest(parent=name):
                    root = Path(folder) / name / 'project'
                    self.canonical_inventories(root)
                    for ignored in ('.local', '.git', 'target', 'fuzz/target', '.cargo-deny-advisory-dbs'):
                        output = root / ignored
                        output.mkdir(parents=True)
                        (output / 'generated.rs').write_text('// generated\n' * 501)
                        (output / 'ignored.md').write_text('[missing](absent.md)')
                    code = root / 'src/target'
                    code.mkdir(parents=True)
                    source = code / 'module.rs'
                    source.write_text('// code\n' * 500)
                    self.assertEqual(check(root), [])
                    source.write_text('// code\n' * 501)
                    (root / 'README.md').write_text('[missing](absent.md)')
                    self.assertCountEqual(check(root), [
                        f'{source}: exceeds 500 lines',
                        f'{root / "README.md"}: missing link absent.md',
                    ])

    def test_check_does_not_read_special_files_or_follow_script_links(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.canonical_inventories(root)
            scripts = root / 'scripts'
            scripts.mkdir()
            (scripts / 'link.py').symlink_to(root / 'missing')
            os.mkfifo(scripts / 'stream.py')
            (root / 'README.md').symlink_to(root / 'missing')
            # A future regression must fail the test instead of waiting for a writer.
            original = Path.open

            def open_regular(path, *args, **kwargs):
                if path.name == 'stream.py':
                    self.fail('repository check attempted to open a FIFO')
                return original(path, *args, **kwargs)

            with patch.object(Path, 'open', open_regular):
                issues = check(root)
            for path in ('link.py', 'stream.py', 'README.md'):
                self.assertTrue(any(path in issue and 'regular' in issue for issue in issues))
            self.assertIn('stream.py: expected a regular script', issues)
            self.assertIn('link.py: expected a regular script', issues)
            scripts.rename(root / 'linked')
            scripts.symlink_to(root / 'linked', target_is_directory=True)
            with patch.object(Path, 'open', open_regular):
                self.assertIn('Expected a real scripts directory', check(root))

    def test_limits_and_unpinned_actions_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.canonical_inventories(root)
            (root / "crates").mkdir()
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".github/workflow-policy.toml").write_text("version = 1\n[local_actions]\n[local_workflows]\n")
            (root / "crates/bad.rs").write_text("x\n" * 501)
            (root / ".github/workflows/ci.yaml").write_text("jobs: {check: {steps: [{uses: actions/checkout@main}]}}")
            self.assertEqual(len(check(root)), 2)

    def test_broken_document_link_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.canonical_inventories(root)
            (root / "README.md").write_text("[missing](missing.md)")
            self.assertEqual(len(check(root)), 1)

    def test_codeql_workflow_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.canonical_inventories(root)
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".github/workflow-policy.toml").write_text("version = 1\n[local_actions]\n[local_workflows]\n")
            (root / ".github/workflows/codeql.yaml").write_text("jobs: {check: {steps: [{uses: github/codeql-action/init@" + "a" * 40 + "}]}}")
            self.assertEqual(len(check(root)), 1)

    def test_angle_bracket_links_accept_urls_and_existing_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.canonical_inventories(root)
            (root / 'local document.md').write_text('Documentation')
            (root / 'README.md').write_text('[source](<https://example.invalid/spec>)\n[local](<local document.md>)')
            self.assertEqual(check(root), [])
            (root / 'README.md').write_text('[missing](<missing document.md>)')
            self.assertEqual(len(check(root)), 1)
