"""Independent content vectors across Git object formats and hostile filenames."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from release_source import source_tree_sha256


class SourceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args])

    def init(self, fmt):
        self.git('init', '-q', '--object-format=' + fmt)

    def test_identical_direct_content_vector_in_both_object_formats(self):
        original = self.root
        for fmt in ('sha1', 'sha256'):
            self.root = original / fmt
            self.root.mkdir()
            self.init(fmt)
            filename = b'dir/\xff\t\n'
            (self.root / 'dir').mkdir()
            (self.root / os.fsdecode(filename)).write_bytes(b'\x00\xff')
            (self.root / 'exec').touch(mode=0o755)
            (self.root / 'link').symlink_to('/missing-test-target')
            self.git('add', '.')
            self.git('update-index', '--chmod=+x', 'exec')
            tree = self.git('write-tree').strip().decode()
            fields = (b'100644', filename, b'\x00\xff', b'100755', b'exec', b'',
                      b'120000', b'link', b'/missing-test-target')
            expected = hashlib.sha256(b'runasmidja-source-tree-v1\0' + b''.join(
                len(f).to_bytes(8, 'big') + f for f in fields)).hexdigest()
            (self.root / os.fsdecode(filename)).write_bytes(b'worktree changed')
            self.assertEqual(source_tree_sha256(self.root, tree), expected)
            seen = {expected}
            for edit in ('content', 'mode', 'path', 'delete'):
                if edit == 'content':
                    self.git('add', '.')
                elif edit == 'mode':
                    self.git('update-index', '--chmod=-x', 'exec')
                elif edit == 'path':
                    self.git('mv', 'link', 'renamed')
                else:
                    self.git('update-index', '--force-remove', 'renamed')
                changed = source_tree_sha256(self.root, self.git('write-tree').strip().decode())
                self.assertNotIn(changed, seen)
                seen.add(changed)

    def test_inventory_and_blob_budgets_and_submodule(self):
        self.init('sha1')
        for name in ('a', 'b'):
            (self.root / name).write_bytes(b'abc')
        self.git('add', '.')
        tree = self.git('write-tree').strip().decode()
        for limit, value, error in [('MAX_LISTING', 8, RuntimeError), ('MAX_FILES', 1, ValueError),
                                    ('MAX_BLOB', 2, ValueError), ('MAX_TOTAL', 5, ValueError)]:
            with self.subTest(limit=limit), patch('release_source.' + limit, value), self.assertRaises(error):
                source_tree_sha256(self.root, tree)
        self.git('update-index', '--add', '--cacheinfo', '160000,' + '1' * 40 + ',nested')
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            source_tree_sha256(self.root, self.git('write-tree').strip().decode())
