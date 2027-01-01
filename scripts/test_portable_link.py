"""Safety checks for the optional cross-target harness."""
import unittest

from check_freshness import target_test_wheel
from portable_link import function_symbols


class PortableTests(unittest.TestCase):
    def test_exact_function(self):
        line = '0000000a T _RNvCstub17verify_checkpoint\n'
        name = 'verify_checkpoint'
        self.assertEqual(function_symbols(line, [name]), {name: '_RNvCstub17verify_checkpoint'})
        for listing in ('', line * 2, line.replace(' T ', ' B '),
                        line.replace('17', '16'), line.strip() + 'more'):
            with self.assertRaises(RuntimeError):
                function_symbols(listing, [name])
        for names in ([name, name], ['--flag'], [' bad'], ['foo;bar']):
            with self.assertRaises(ValueError):
                function_symbols(line, names)

    def test_emulator_is_pinned_and_available(self):
        digest = '2' * 64
        wheel = dict(packagetype='bdist_wheel', yanked=False, digests=dict(sha256=digest))
        data = dict(info=dict(version='1.2.3'), vulnerabilities=[], urls=[wheel])
        pin = 'unicorn==1.2.3 --hash=sha256:' + digest
        self.assertTrue(target_test_wheel(pin + '\n', data))
        for mismatch in (pin + '\nother', pin + '2', pin.replace('1.2.3', '1.2.2'),
                         pin.replace('unicorn', 'other')):
            self.assertFalse(target_test_wheel(mismatch, data))
        for changes in (dict(yanked=True), dict(yanked=0), dict(packagetype='sdist'),
                        dict(digests=dict(sha256='0' * 64))):
            self.assertFalse(target_test_wheel(pin, dict(data, urls=[dict(wheel, **changes)])))
        with self.assertRaises(ValueError):
            target_test_wheel(pin, dict(data, vulnerabilities=[{}]))
