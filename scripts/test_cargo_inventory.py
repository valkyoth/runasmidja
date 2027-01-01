"""Rust inventory, exact Cargo edges and failure-safe generation."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cargo_inventory as inventory


class InventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for file in ('Cargo.lock', 'scripts/ci-tools.lock', 'sbom/' + inventory.NAME):
            (self.root / file).parent.mkdir(exist_ok=True)
            shutil.copyfile(inventory.ROOT / file, self.root / file)
        self.target = self.root / 'sbom' / inventory.NAME
        self.raw = self.target.read_bytes()
        self.report = json.loads(self.raw)

    def test_committed_workspace_and_dependencies_match(self):
        inventory.check(self.root)
        for fault in ('missing', 'wrong-version', 'license', 'extra-dependency', 'missing-dependency',
                      'edge', 'tool', 'duplicate', 'reference', 'description', 'path'):
            report = copy.deepcopy(self.report)
            group = report['metadata']['component']['components']
            if fault == 'missing':
                group.pop()
            elif fault == 'wrong-version':
                group[0]['version'] = '0.0.0'
            elif fault == 'license':
                group[0]['licenses'] = []
            elif fault == 'extra-dependency':
                report['components'].append(group[0])
            elif fault == 'missing-dependency':
                report['components'].pop()
            elif fault == 'edge':
                report['dependencies'][0]['dependsOn'].pop()
            elif fault == 'tool':
                report['metadata']['tools'][0]['version'] = '0.0.0'
            elif fault == 'duplicate':
                group.append(group[0])
            elif fault == 'reference':
                group[0]['bom-ref'] = group[1]['bom-ref']
            elif fault == 'description':
                report['components'][0]['description'] += 'changed'
            else:
                report['note'] = '/home/runner/private'
            with self.subTest(fault=fault), self.assertRaises((ValueError, RuntimeError)):
                inventory.verify(report, self.root)

    def test_failure_does_not_damage_previous_evidence(self):
        for fault in (RuntimeError('generator error'), SimpleNamespace(stdout=b'{'),
                      SimpleNamespace(stdout=self.raw), SimpleNamespace(stdout=b'{}')):
            with patch.object(inventory, 'run_bounded', side_effect=[fault]) as command, \
                 patch.object(inventory.os, 'replace', side_effect=OSError('rename')), \
                 self.assertRaises((ValueError, RuntimeError, OSError)):
                inventory.generate(self.root)
            self.assertTrue(command.call_args.kwargs['binary'])
            self.assertEqual(command.call_args.kwargs['env']['CARGO_NET_OFFLINE'], 'true')
            self.assertEqual(list(self.target.parent.iterdir()), [self.target])
            self.assertEqual(self.target.read_bytes(), self.raw)

    def test_publish_validated_bytes_without_following_links(self):
        with patch.object(inventory, 'run_bounded', return_value=SimpleNamespace(stdout=self.raw)):
            self.target.unlink()
            unrelated = self.root / 'outside'
            unrelated.write_text('retained')
            self.target.symlink_to(unrelated)
            with self.assertRaises(ValueError):
                inventory.generate(self.root)
            self.assertEqual(unrelated.read_text(), 'retained')
            self.target.unlink()
            inventory.generate(self.root)
            inventory.check(self.root)
            self.assertEqual(self.target.read_bytes(), self.raw)
