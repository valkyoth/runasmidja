"""Run the release metadata gate on disposable Git histories with synthetic reviews."""
import contextlib
import hashlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

from check_release import check
from release_source import source_tree_sha256
from release_evidence import candidate_scope, scope_at

VERSION = '0.10.0'
REPORT = 'security/pentest/v0.10.0.md'
SCOPE = 'docs/releases/v0.10.0-scope.toml'
ARTIFACT = 'sbom/test.cdx.json'


class ReleaseEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.git('config', 'tag.gpgsign', 'false')
        self.git('config', 'core.hooksPath', '/dev/null')
        self.git('commit', '--allow-empty', '-qm', 'baseline')
        self.base = self.git('rev-parse', 'HEAD')
        self.git('tag', 'v0.9.0')
        self.write(SCOPE, f"""schema = 1
version = "0.10.0"
baseline = "v0.9.0"
baseline_commit = "{self.base}"
assessor = "test"
reviewer = "test"
artifacts = ["{ARTIFACT}"]
[targets]
native = "fixture-test"
""")
        self.write('Cargo.toml', '[workspace.package]\nversion = "0.10.0"\n')
        self.write('release-notes/v0.10.0.md', 'Fixture only')
        self.write(ARTIFACT, '{"bomFormat":"CycloneDX","specVersion":"1.5",'
                   '"components":[{"name":"test","type":"library"}]}\n')
        self.commit('candidate')
        self.candidate = self.git('rev-parse', 'HEAD')
        digest = source_tree_sha256(self.root, self.candidate)
        self.artifact_hash = hashlib.sha256((self.root / ARTIFACT).read_bytes()).hexdigest()
        self.report = f"""Status: PASS
Reviewed commit: {self.candidate}
Source SHA256: {digest}
Unresolved critical: 0
Unresolved high: 0
Unresolved medium: 0
Unresolved low: 0
"""
        for heading in ('Findings', 'Commands', 'Results', 'Remediation', 'Retest', 'Limitations'):
            self.report += f'\n## {heading}\n\nSynthetic review fixture only.\n'
        self.report += f'''
```toml
schema = 1
assessor = "test"
reviewer = "test"
decision = "accept-scoped-source"
disposition = "No findings in synthetic scope."
[targets]
native = "PASS: fixture target completed"
[artifacts]
"{ARTIFACT}" = "{self.artifact_hash}"
```
'''

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, title):
        self.git('add', '.')
        self.git('commit', '-qm', title)

    def assess(self, text):
        self.write(REPORT, text)
        self.commit('assessment')

    def test_metadata_only_round_trip_and_dirty_rejection(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            check(VERSION, self.root, describe=True)
            self.assess(self.report)
            check(VERSION, self.root)
        self.assertIn(self.artifact_hash, output.getvalue())
        self.assertIn('metadata: PASS', output.getvalue())
        self.write('extra', 'unreviewed')
        with self.assertRaisesRegex(ValueError, 'Clean candidate'):
            check(VERSION, self.root)

    def test_review_omissions_conflicts_and_substitution(self):
        for old, new in [
            ('Status: PASS', 'Status: PASS\nStatus: NOT RUN'),
            ('Status: PASS', 'Status: PASS\n status: NOT RUN'),
            ('## Results', '## Results\n\n  status : NOT RUN'),
            ('## Findings', '## Findings\n\n  unresolved HIGH: 1'),
            ('Status: PASS', '~~~\nStatus: PASS'),
            ('## Results', '<!--\n## Results'),
            ('## Results', '    ```\n## Results'),
            ('Unresolved high: 0', 'Unresolved high: 01'),
            ('Unresolved low: 0', 'Unresolved low: unknown'),
            ('## Results\n\nSynthetic review fixture only.', '## Results'),
            ('## Findings', '## Findings\n\ntext\n\n## Findings'),
            ('Status: PASS', '## Early narrative\n\nStatus: PASS'),
            ('reviewer = "test"', 'reviewer = "stranger"'),
            ('assessor = "test"', ''), ('decision = "accept-scoped-source"', ''),
            ('disposition = "No findings in synthetic scope."', 'disposition = ""'),
            ('native = "PASS: fixture target completed"', ''),
            ('PASS: fixture target completed', 'NOT RUN'),
            ('PASS: fixture target completed', 'PASS:  '),
            ('[artifacts]', 'unexpected = "PASS: unsupported target"\n[artifacts]'),
            (self.artifact_hash, '0' * 64), (ARTIFACT, '../private.cdx.json'),
            (source_tree_sha256(self.root, self.candidate), hashlib.sha256(subprocess.check_output(
                ['git', 'cat-file', 'tree', 'HEAD^{tree}'], cwd=self.root)).hexdigest()),
            ('Source SHA256: ', 'Source SHA256: a'), (self.candidate, self.base),
        ]:
            with self.subTest(old=old, new=new):
                self.git('checkout', '-q', '--detach', self.candidate)
                self.assess(self.report.replace(old, new))
                with self.assertRaises(ValueError):
                    check(VERSION, self.root)

    def test_plain_narrative_does_not_accept_raw_markup_or_comment_endings(self):
        for raw in ('--!>', '-->', '<!--', '<!-- hidden --!>', '<!-- hidden -->',
                    '<details>hidden</details>', '<!---->', '<!--\n## Hidden\n--!>'):
            with self.subTest(raw=raw):
                self.git('checkout', '-q', '--detach', self.candidate)
                self.assess(self.report.replace('## Results\n', '## Results\n\n' + raw + '\n'))
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, 'hidden'):
                    check(VERSION, self.root)

    def test_markdown_and_escaped_comparisons_remain_valid(self):
        self.assess(self.report.replace('## Results\n',
            '## Results\n\n**Accepted** 1 &lt; 2, 3 > 2. See [policy](docs/RELEASE_EVIDENCE.md).\n'))
        with contextlib.redirect_stdout(io.StringIO()):
            check(VERSION, self.root)

    def test_scope_and_artifact_safety(self):
        orig = (self.root / SCOPE).read_text()
        for before, after in [('schema = 1', 'schema = true'), (ARTIFACT, '../../private'),
                              ('native = "fixture-test"', ''), ('"test"', '" "'),
                              ('"0.10.0"', '"0.9.0"')]:
            self.write(SCOPE, orig.replace(before, after))
            self.commit('invalid contract')
            with self.assertRaises(ValueError):
                scope_at(self.root, self.git('rev-parse', 'HEAD'), VERSION)
        self.write(SCOPE, orig)
        (self.root / ARTIFACT).unlink()
        (self.root / ARTIFACT).symlink_to('/unavailable')
        self.commit('symlink')
        with self.assertRaisesRegex(ValueError, 'regular evidence'):
            check(VERSION, self.root, describe=True)

    def test_hashing_garbage_or_ambiguous_inventory_is_not_evidence(self):
        good = (self.root / ARTIFACT).read_text()
        for data in ('not JSON', '{}', good.replace('"1.5"', '"unknown"'),
                     good.replace('"test"', '""'), good.replace('{"bomFormat"', '{"bomFormat":"bad","bomFormat"')):
            self.write(ARTIFACT, data)
            self.commit('invalid inventory')
            with self.assertRaisesRegex(ValueError, 'Invalid committed inventory'):
                check(VERSION, self.root, describe=True)
        other = 'sbom/images/valkey.cdx.json'
        self.write(SCOPE, (self.root / SCOPE).read_text().replace(ARTIFACT, other))
        self.write(other, good.replace('{"bomFormat"', '{"metadata":{"component":{"name":"runasmidja/postgres@image"}},"bomFormat"'))
        self.commit('service mismatch')
        with self.assertRaisesRegex(ValueError, 'Invalid committed inventory'):
            check(VERSION, self.root, describe=True)

    def test_missing_assessment_mixed_commit_merge_and_moved_baseline(self):
        with self.assertRaisesRegex(ValueError, 'regular evidence'):
            check(VERSION, self.root)
        self.write('extra', 'unreviewed')
        self.assess(self.report)
        with self.assertRaisesRegex(ValueError, 'report-only'):
            check(VERSION, self.root)
        mixed = self.git('rev-parse', 'HEAD')
        merge = self.git('commit-tree', 'HEAD^{tree}', '-p', self.candidate, '-p', mixed, '-m', 'merge')
        self.git('checkout', '-q', '--detach', merge)
        with self.assertRaisesRegex(ValueError, 'one reviewed parent'):
            check(VERSION, self.root)
        self.git('tag', '-f', 'v0.9.0', mixed)
        with self.assertRaisesRegex(ValueError, 'baseline'):
            candidate_scope(self.root, self.candidate, VERSION)
