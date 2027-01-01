"""Offline hosted admission, direct declarations, inventory integrity and registry updates."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_freshness
import hosted_cargo as hosted


class HostedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ('Cargo.toml', 'hosted/Cargo.toml', 'hosted/Cargo.lock', 'docs/upstream-lock.json',
                     'hosted/runasmidja-openbao/Cargo.toml', 'sbom/hosted.cdx.json'):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(hosted.ROOT / name, target)

    def test_exact_transitive_build_and_platform_coverage(self):
        inventory = hosted.check(self.root)
        items = hosted.index(inventory['components'])
        self.assertIn('cc', [p['name'] for p in items.values()])
        self.assertGreater(len([p for p in items.values() if p['name'] == 'windows-link']), 1)
        for name in ('aws-lc-sys', 'openbao-sdk', 'serde_derive'):
            fields = next(p['properties'] for p in items.values() if p['name'] == name)
            self.assertRegex(fields[1]['value'], 'custom-build|proc-macro')

    def test_reject_undeclared_changes(self):
        for file, before, after in (
            ('hosted/Cargo.toml', 'unsafe_code = "forbid"', 'unsafe_code = "allow"'),
            ('hosted/Cargo.toml', 'overflow-checks = true', 'overflow-checks = false'),
            ('hosted/Cargo.lock', 'registry+', 'git+'),
            ('hosted/Cargo.lock', 'checksum = "', 'checksum = "0'),
            ('hosted/runasmidja-openbao/Cargo.toml', '../../crates/', '../../external/'),
            ('hosted/runasmidja-openbao/Cargo.toml', 'publish = false', 'publish = true'),
            ('hosted/runasmidja-openbao/Cargo.toml', 'workspace = true', 'workspace = false'),
            ('hosted/runasmidja-openbao/Cargo.toml', 'default-features = false', 'default-features = true'),
            ('hosted/runasmidja-openbao/Cargo.toml', '"rustls-tls"', '"native-tls"'),
            ('hosted/runasmidja-openbao/Cargo.toml', '"token"', '"token", "operator-ops"'),
        ):
            target = self.root / file
            original = target.read_text()
            self.assertIn(before, original)
            target.write_text(original.replace(before, after))
            with self.subTest(field=before), self.assertRaises((ValueError, KeyError)):
                hosted.check(self.root)
            target.write_text(original)

    def test_corruption(self):
        inventory = hosted.check(self.root)
        for field in ('edge', 'checksum', 'features', 'duplicate', 'missing', 'disclosure'):
            doc = copy.deepcopy(inventory)
            items = doc['components']
            sdk = next(p for p in items if p['name'] == 'openbao-sdk')
            if field == 'checksum':
                sdk['hashes'][0]['content'] = 'f' * 64
            elif field == 'features':
                sdk['properties'][0]['value'] += ',default'
            elif field == 'duplicate':
                items.append(items[0])
            elif field == 'edge':
                doc['dependencies'][0]['dependsOn'].append('changed')
            elif field == 'missing':
                items.pop()
            else:
                sdk['description'] = '/home/runner/private'
            with self.subTest(fault=field), self.assertRaises((ValueError, RuntimeError)):
                hosted.verify(doc, self.root)

    def test_hosted_registry_and_compatible_updates(self):
        locked, _, _ = hosted.graph(self.root)
        def registry(url):
            name = url.split('/')[-1]
            current = hosted.direct(self.root)[name]
            checksum = locked[name + '@' + current]['checksum']
            return json.dumps({'versions': [{'num': current, 'checksum': checksum, 'yanked': False}]})

        seen = []
        def check(name, expected, read):
            seen.append(name)
            self.assertEqual(expected, read())

        with patch.object(check_freshness, 'fetch', side_effect=registry), \
             patch.object(check_freshness, 'run_bounded') as update:
            check_freshness.hosted(check, self.root)
            self.assertEqual(len(seen), len(hosted.direct(self.root)) + 1)
            self.assertEqual(update.call_args.args[:3], ('cargo', 'update', '--locked'))
            update.side_effect = RuntimeError('transitive drift')
            with self.assertRaises(RuntimeError):
                check_freshness.hosted(check, self.root)
