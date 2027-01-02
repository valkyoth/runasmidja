"""Check the closed boundary from public Rust metadata to generated files."""
import json
import unittest

from build_catalogue import parse, render


ROW = ['hex.encode', '1', 'Hex encoder', 'Help.', 'Bytes', 'Bytes', '32768', '65536',
       'Streaming', 'false', *(['false'] * 4), 'Ok', '4f6b', 'limit_exceeded',
       'case', 'Letter case', 'choice', 'lower,upper', 'lower']


def record(row):
    return '\t'.join(row) + '\n'


class PublicCatalogue(unittest.TestCase):
    def test_require_every_field_and_single_identity(self):
        for i in range(len(ROW)):
            with self.subTest(field=i):
                with self.assertRaises(ValueError):
                    render(record(ROW[:i] + ROW[i + 1:]))
                with self.assertRaises(ValueError):
                    render(record(ROW[:i] + [''] + ROW[i + 1:]))
        for source in ['', record(ROW) * 2, record(ROW) * 17]:
            with self.assertRaises(ValueError):
                render(source)

    def test_reject_untrusted_or_private_metadata(self):
        for i, bad in [
                (0, '__proto__'), (0, 'Hex.encode'), (1, '0'), (1, '4294967296'),
                (2, '<img>'), (3, 'link [click](./path)'), (3, 'Help\u202e.'),
                (4, 'Text'), (5, 'Url'), (6, '0'), (6, '32769'), (7, '65537'),
                (8, 'Network'), (9, '0'), *[(i, 'true') for i in range(10, 14)],
                (14, '```'), (15, 'a|b'), (16, 'error,error'), (16, '8bad'), (16, 'X8'), (17, 'x-y'),
                (18, 'Label\ntext'), (19, 'secret'), (20, 'a,a'), (21, 'Upper')]:
            with self.subTest(field=i, bad=bad):
                with self.assertRaises(ValueError):
                    render(record(ROW[:i] + [bad] + ROW[i + 1:]))

    def test_project_one_canonical_definition_into_every_client(self):
        result = render(record(ROW))
        schema = json.loads(result['docs/api/operation.schema.json'])['oneOf'][0]
        self.assertFalse(schema['additionalProperties'])
        self.assertEqual(schema['required'], ['operation', 'revision', 'arguments'])
        arguments = schema['properties']['arguments']
        self.assertFalse(arguments['additionalProperties'])
        self.assertEqual(arguments['required'], [])
        self.assertEqual(arguments['properties']['case'], {
            'type': 'string', 'enum': ['lower', 'upper'], 'default': 'lower'})
        self.assertIn('Letter case', result['docs/OPERATIONS.md'])
        self.assertIn('"values":["lower","upper"]', result['web/operations.mjs'])
        byte = render(record(ROW[:17] + ['mask', 'Mask', 'byte', '32']))
        obj = json.loads(byte['docs/api/operation.schema.json'])['oneOf'][0]
        field = obj['properties']['arguments']
        self.assertEqual(field['required'], ['mask'])
        self.assertEqual(field['properties']['mask'], {
            'type': 'integer', 'minimum': 0, 'maximum': 255})
        self.assertIsNone(parse(record(ROW[:17] + ['none']))[0]['argument'])
