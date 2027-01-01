"""Negative fixtures for assessment status and exact-source binding."""
import tempfile
import unittest
from pathlib import Path
from check_release import validate_report
from probe_image import INPUTS, probe_inputs

class ReleaseTests(unittest.TestCase):
    def test_test_results_do_not_qualify_as_assessment(self):
        self.assertTrue(validate_report('Status: NOT RUN\nTests passed\n'))

    def test_complete_report_shape(self):
        report = 'Status: PASS\nReviewed commit: ' + 'a' * 40 + '\nSource SHA256: ' + 'b' * 64 + '\nUnresolved critical: 0\nUnresolved high: 0\n'
        for heading in ('Findings', 'Commands', 'Results', 'Remediation', 'Retest', 'Limitations'):
            report += '\n## ' + heading + '\n\nEvidence.\n'
        self.assertEqual(validate_report(report), [])
        self.assertTrue(validate_report(report.replace('Unresolved high: 0', 'Unresolved high: 1')))

    def test_digest_changes_on_source_but_not_report(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in INPUTS:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text('original')
            original = probe_inputs(root)
            (root / 'security/pentest').mkdir(parents=True)
            (root / 'security/pentest/v0.1.0.md').write_text('report')
            (root / 'unrelated').symlink_to('/dev/zero')
            self.assertEqual(original, probe_inputs(root))
            source = root / 'crates/runasmidja-server/src/main.rs'
            source.write_text('changed')
            self.assertNotEqual(original, probe_inputs(root))
            source.unlink()
            source.symlink_to('/dev/zero')
            with self.assertRaises(OSError):
                probe_inputs(root)

    def test_declared_probe_inputs_cover_current_rust_modules(self):
        root = Path(__file__).resolve().parent.parent
        self.assertEqual({name for name in INPUTS if name.endswith('.rs')},
                         {str(p.relative_to(root)) for p in (root / 'crates/runasmidja-server').rglob('*.rs')})
