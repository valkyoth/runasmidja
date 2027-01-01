"""Independent clients and semantic version-one fixture validation."""
import unittest
from check_client import EXAMPLES, expected, decimal, exercise, parse_json


class ClientTests(unittest.TestCase):
    def test_external_client_has_only_the_facade(self):
        exercise()

    def test_controls_preserve_types_and_duplicate_rejection(self):
        for value in (True, 1, 0, None, 2.3, '1.0', '00', '1\n', ' 1', '1e3',
                      '18446744073709551616', '1' * 40, '+2'):
            with self.assertRaises(ValueError):
                decimal(value)
        with self.assertRaises(ValueError):
            parse_json('{"offset":"0","offset":"1"}')
        for change in ('upload', 'persist', 'recipe', 'elevation', 'length', 'number', 'end',
                       'schema', 'revision', 'reference', 'scope', 'error'):
            data = parse_json(EXAMPLES.read_bytes())
            match change:
                case 'upload' | 'persist': data['plan'][change] = 0
                case 'recipe': data['recipe']['schema'] = True
                case 'elevation': data['recipe']['grant'] = True
                case 'length': data['artifacts'][-1]['length'] = '1'
                case 'number': data['artifacts'][5]['offset'] = 2**53+1
                case 'end': data['artifacts'].pop()
                case 'schema' | 'revision': data['plan'][change] = 1.0
                case 'reference': data['artifacts'][0]['path'] = 'invalid'
                case 'scope': data['unknown'] = []
                case 'error': data['errors'][0]['private'] = 'hidden'
            with self.subTest(change=change), self.assertRaises(ValueError):
                expected(data)
