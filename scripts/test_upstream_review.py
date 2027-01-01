"""F12. No external servers, credentials or registry clients needed."""
import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch, Mock

import check_freshness as freshness


class UpstreamReview(unittest.TestCase):
    def test_require_explicit_registry_withdrawal_status(self):
        for state in (None, '', 'false', 0, 1, True):
            with self.subTest(state=state), self.assertRaises(ValueError):
                freshness.crate_version({'versions': [{'num': '1.2.3', 'yanked': state}]})
        with self.assertRaises(ValueError):
            freshness.crate_version({'versions': [{'num': '1.2.3'}]})
        versions = [{'num': n, 'yanked': False} for n in ('2.0.1', '3.0', '4.0.0-beta.1')]
        self.assertEqual(freshness.crate_version({'versions': versions}), '2.0.1')

    def test_only_stable_published_tags(self):
        record = dict(tag_name='v1.8.3', prerelease=False, draft=False)
        with patch.object(freshness, 'fetch', return_value=json.dumps(record)) as request:
            self.assertEqual(freshness.release_tag('valkyoth/fluxheim'), 'v1.8.3')
            request.assert_called_once_with('https://api.github.com/repos/valkyoth/fluxheim/releases/latest')
        for field, value in (('prerelease', True), ('draft', True), ('draft', 0),
                             ('tag_name', 'v1.9.0-rc.1'), ('tag_name', 'latest'), ('tag_name', None)):
            with self.subTest(field=field), patch.object(
                    freshness, 'fetch', return_value=json.dumps({**record, field: value})), \
                    self.assertRaises(ValueError):
                freshness.release_tag('valkyoth/fluxheim')

    def test_code_mode_never_runs_the_registry_tool(self):
        with patch.object(freshness, 'run_bounded') as run, redirect_stdout(io.StringIO()) as out:
            freshness.references({'proxy': ('tag', 'digest')}, Mock(), code_only=True)
        self.assertIn('skipped', out.getvalue())
        run.assert_not_called()

    def test_full_check_reads_each_exact_tag_and_returns_distinct_digests(self):
        observed = []
        def check(name, expected, read):
            observed.append((name, expected, read()))
        tags = {'proxy': ('repo:a', 'digest1'), 'test': ('repo:b', 'digest2')}
        with patch.object(freshness, 'run_bounded', side_effect=[
                SimpleNamespace(stdout='digest1\n'), SimpleNamespace(stdout='changed\n')]) as run:
            freshness.references(tags, check, code_only=False)
        self.assertEqual(observed, [('proxy image digest', 'digest1', 'digest1'),
                                    ('test image digest', 'digest2', 'changed')])
        self.assertEqual([call.args[-1] for call in run.call_args_list], ['docker://repo:a', 'docker://repo:b'])
        for call in run.call_args_list:
            self.assertEqual(call.args[:2], ('skopeo', 'inspect'))
            self.assertEqual(call.kwargs, {'timeout': 30, 'output_limit': 65536})

    def test_unavailable_metadata_and_drift_set_failure_without_echoing_errors(self):
        registry = Mock(side_effect=TimeoutError('private diagnostic'))
        with patch.object(freshness, 'fetch', registry), \
                patch.object(freshness, 'release_tag', return_value='v99.0.0'), \
                patch.object(freshness, 'run_bounded', return_value=SimpleNamespace(stdout='{"packages":[]}')), \
                redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as failure:
            freshness.main(['--code-only'])
        message = str(failure.exception)
        self.assertIn('verification unavailable (TimeoutError)', message)
        self.assertIn('upstream v99.0.0; review required', message)
        self.assertNotIn('private diagnostic', message)
