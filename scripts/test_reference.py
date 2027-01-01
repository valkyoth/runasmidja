"""Reference snapshots, closed accounting, independent targets and redaction."""
import io
import json
import tarfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from check_reference import check, load, validate
from check_freshness import node_tool
from reference_catalogue import argument, node_name
from reference_snapshots import BASE, SELECTED, TAGS, OUT, ROOT, archive, snapshot, digest


class ReferenceTests(unittest.TestCase):
    def test_exact_frozen_inventory(self):
        data, rows = check()
        table = {item['id']: item for item in rows}
        self.assertEqual(len(table), 506)
        self.assertEqual(table['cc.FromHex']['arguments'][0]['default']['item'], 'Auto')
        self.assertEqual(table['cc.ParseX509CertificateBundles']['suites'], ['ParseX509CertificateBundles'])
        self.assertEqual(len(table['cc.ProtobufDecode']['arguments']), 3)
        self.assertEqual(sum(len(x['arguments']) for x in rows), 1294)
        self.assertEqual(sum(x['node_excluded'] for x in rows), 10)
        self.assertEqual(data['captures']['selected'], SELECTED)
        self.assertEqual(sum(len(t['recipes']) for t in data['recipes']), 2257)

    def test_malformed_and_premature_evidence(self):
        for fault in ('missing', 'extra', 'source', 'alias', 'credit', 'index', 'default', 'suite',
                      'target', 'workbench', 'prior', 'delta', 'archive'):
            data, _ = load(OUT)
            row = data['operations-a-k'][0]
            args = next(o['arguments'] for o in data['operations-l-z'] if o['arguments'])
            match fault:
                case 'missing': data['operations-l-z'].pop()
                case 'extra': data['recipes'].append(data['recipes'][0])
                case 'source': row['sha256'] = '0' * 64
                case 'alias': row['node_alias'] = 'invented'
                case 'credit': row['parity'] = 'exact'
                case 'index': args[0]['position'] = 1
                case 'default': args[0].pop('default')
                case 'suite': data['recipes'][0]['recipes'].append([10**8, ['cc.Invalid']])
                case 'target': row['required'].pop()
                case 'workbench': data['workbench'][0]['owner'] = '0.999.0'
                case 'prior': data['prior-recipes'].clear()
                case 'delta': data['captures']['changed_files'].pop()
                case 'archive': data['captures']['snapshots'][BASE]['archive'] = ''
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                validate(data)

    def test_exact_fingerprint_binds_even_compatible_mutations(self):
        data, _ = load(OUT)
        with patch('check_reference.load', return_value=(data, 'invalid')):
            with self.assertRaisesRegex(ValueError, 'reviewed content'):
                check()

    def test_node_alias_and_default_selection(self):
        for expected, stem in [('fromHex', 'FromHex'), ('AES', 'AES'), ('Return', 'Return'),
                               ('SHA2', 'SHA2'), ('a1B', 'a1B')]:
            self.assertEqual(node_name(stem + '.mjs'), expected)
        raw = dict(name='Unit', type='option', value=['[group]', 'abc', 'def'], defaultIndex=1)
        self.assertEqual(argument(3, raw)['default']['item'], 'def')
        for wrong in [-1, 2, '0', True]:
            with self.assertRaises(ValueError):
                argument(0, {**raw, 'defaultIndex': wrong})
        self.assertEqual(argument(2, dict(name='label', type='label'))['default']['kind'], 'absent')
        self.assertFalse(argument(0, dict(name='flag', type='boolean', value=False))['default']['item'])
        item = argument(1, dict(name='choice', type='editableOption', value=[{'name': 'demo', 'value': 'example'}]))
        self.assertNotIn('example', json.dumps(item))

    def test_archive_identity_checked_before_parsing(self):
        with TemporaryDirectory() as temp, patch('reference_snapshots.CACHE', Path(temp)):
            with self.assertRaises(ValueError):
                archive(BASE, False)
            file = Path(temp, TAGS[BASE][1] + '.tar.gz')
            file.write_bytes(b'wrong input')
            with self.assertRaisesRegex(ValueError, 'identity mismatch'):
                archive(BASE, False)

    def test_no_archive_extraction_or_external_paths(self):
        def read(entries):
            result = io.BytesIO()
            with tarfile.open(fileobj=result, mode='w:gz') as tree:
                for name, kind in entries:
                    entry = tarfile.TarInfo(name)
                    entry.type = kind
                    tree.addfile(entry)
            return snapshot(result.getvalue(), 'test')

        file = 'CyberChef-test/LICENSE'
        self.assertEqual(read([(file, tarfile.REGTYPE)]), ({'LICENSE': digest(b'')}, {}))
        for entries in [[(file, tarfile.REGTYPE)] * 2, [(file, tarfile.SYMTYPE)], [(file, tarfile.LNKTYPE)],
                        [('CyberChef-test/../LICENSE', tarfile.REGTYPE)], [('/wrong', tarfile.REGTYPE)]]:
            with self.assertRaises(ValueError):
                read(entries)

    def test_optional_parser_is_pinned(self):
        folder = ROOT / 'tests/reference-driver'
        driver = json.loads((folder / 'package-lock.json').read_text())['packages']['node_modules/acorn']
        release = {'version': driver['version'], 'dist': {'tarball': driver['resolved'],
                                                         'integrity': driver['integrity']}}
        with patch('check_freshness.fetch', return_value=json.dumps(release)):
            self.assertTrue(node_tool(ROOT, 'reference-driver', 'acorn'))
            with self.assertRaises(ValueError):
                node_tool(ROOT, 'other-driver', 'acorn')
            release['dist']['integrity'] = 'bad'
        with patch('check_freshness.fetch', return_value=json.dumps(release)):
            self.assertFalse(node_tool(ROOT, 'reference-driver', 'acorn'))
