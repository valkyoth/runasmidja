"""Independent clients and semantic version-one fixture validation."""
import unittest
from check_client import EXAMPLES, SEARCH, expected, decimal, exercise, parse_json, search_rows


class ClientTests(unittest.TestCase):
    def test_external_client_has_only_the_facade(self):
        exercise()

    def test_search_examples_exclude_raw_and_unauthorized_fields(self):
        for change in ('schema', 'limit', 'cursor', 'handle', 'payload', 'count',
                       'authority', 'provider', 'typo', 'unsafe_id', 'null', 'types', 'missing'):
            data = parse_json(SEARCH.read_bytes())
            match change:
                case 'schema': data['page']['schema'] = True
                case 'limit': data['more']['limit'] = 1.0
                case 'cursor': data['more']['cursor'] = 'Z' * 32
                case 'handle': data['page']['next'] = data['more']['cursor'] = '/' * 32
                case 'payload': data['page']['hits'][0]['snippet'] = 'hidden'
                case 'count': data['page']['total'] = 99
                case 'authority': data['first']['principal'] = 'forged'
                case 'provider': data['profiles'][0]['url'] = 'private'
                case 'typo': data['profiles'][1]['typoTolerance'] = 0
                case 'unsafe_id': data['page']['hits'][0]['id'] = 2**53 + 1
                case 'null': data['page']['next'] = data['more']['cursor'] = None
                case 'types': data['profiles'][0]['syntax'] = True
                case 'missing': data['profiles'].pop()
            with self.subTest(change=change), self.assertRaises(ValueError):
                search_rows(data)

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
