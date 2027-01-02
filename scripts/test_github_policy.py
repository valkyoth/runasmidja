"""Platform-setting denials and minimal workflow bootstrap ordering regressions."""
import json
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import check_github_policy as policy
from workflow_yaml import load
from public_build_policy import public_actions

ROOT = Path(__file__).resolve().parent.parent
GOOD = {'enabled': True, 'sha_pinning_required': True, 'allowed_actions': 'all'}


class GitHubPolicyTests(unittest.TestCase):
    def test_platform_setting_requires_boolean_true(self):
        policy.validate(GOOD)
        for field in ('enabled', 'sha_pinning_required'):
            for value in (False, None, 'true', 1, [], {}):
                data = dict(GOOD, **{field: value})
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    policy.validate(data)
            data = dict(GOOD); del data[field]
            with self.assertRaises(ValueError): policy.validate(data)
        for value in (None, [], 'true', {}):
            with self.assertRaises(ValueError): policy.validate(value)

    def test_allowlist_can_be_more_restrictive(self):
        for mode in ('all', 'selected', 'local_only'):
            policy.validate(dict(GOOD, allowed_actions=mode))
        for mode in ('unknown', None, ''):
            with self.assertRaises(ValueError): policy.validate(dict(GOOD, allowed_actions=mode))

    def test_live_checker_is_read_only_and_fails_closed(self):
        with patch.object(policy.subprocess, 'run', return_value=SimpleNamespace(stdout=json.dumps(GOOD))) as run:
            policy.check()
            args, options = run.call_args
            self.assertEqual(args[0], ['gh', 'api', '--hostname', 'github.com', policy.ENDPOINT])
            self.assertTrue(options['check'])
            self.assertEqual(options['timeout'], 30)
        for output in ('{', '{}', json.dumps(dict(GOOD, sha_pinning_required=False))):
            with patch.object(policy.subprocess, 'run', return_value=SimpleNamespace(stdout=output)):
                with self.assertRaises(ValueError): policy.check()
        for error in (subprocess.CalledProcessError(1, 'gh'), subprocess.TimeoutExpired('gh', 30)):
            with patch.object(policy.subprocess, 'run', side_effect=error):
                with self.assertRaises(type(error)): policy.check()

    def test_dependabot_and_weekly_audits_cover_both_graphs(self):
        updates = load(ROOT/'.github/dependabot.yml')['updates']
        cargo = [u for u in updates if u['package-ecosystem'] == 'cargo']
        self.assertEqual(len(cargo), 1)
        self.assertEqual(cargo[0]['schedule']['interval'], 'weekly')
        self.assertEqual(cargo[0]['directories'], ['/', '/hosted'])
        workflow = load(ROOT/'.github/workflows/freshness.yml')
        self.assertIn('schedule', workflow['on'])
        steps = workflow['jobs']['review']['steps']
        self.assertEqual(steps[3], {'id': 'auditor', 'run': 'scripts/install_ci_tools.sh --audit-only'})
        # Execute the actual shell block with a stand-in for the auditor.
        # Both lockfiles must be checked even when the first reports a finding.
        for fail in ('neither', 'Cargo.lock', 'hosted/Cargo.lock'):
            script = 'cargo() { echo "$*"; [[ "$3" != "' + fail + '" ]]; }\n' + steps[4]['run']
            result = subprocess.run(['bash','-eo','pipefail','-c',script], capture_output=True,
                                    text=True, timeout=5)
            self.assertEqual(result.returncode, int(fail != 'neither'))
            self.assertCountEqual(result.stdout.splitlines(), [
                'audit --file Cargo.lock --deny warnings',
                'audit --file hosted/Cargo.lock --deny warnings'])

    def test_weekly_freshness_is_independent_after_successful_bootstrap(self):
        job = load(ROOT / '.github/workflows/freshness.yml')['jobs']['review']
        self.assertNotIn('continue-on-error', job)
        steps = job['steps']
        for step in steps:
            self.assertNotIn('continue-on-error', step)
        for step in steps[:5]:
            self.assertNotIn('if', step)
        # A skipped installer means checkout or policy validation failed.
        # An attempted installer is enough, independent of audit results.
        guard = "${{ !cancelled() && (steps.auditor.outcome == 'success' || steps.auditor.outcome == 'failure') }}"
        self.assertEqual(steps[5:], [
            {'if': guard, 'run': 'sudo apt-get update && sudo apt-get install -y skopeo'},
            {'if': guard, 'run': 'python3 scripts/check_freshness.py'},
        ])

    def test_current_workflows_validate_before_workload(self):
        # Single-job contract: adding independent jobs requires explicit review
        # and a needs dependency on a minimal policy job before this test changes.
        paths = sorted((ROOT / '.github/workflows').glob('*.y*ml'))
        self.assertEqual({p.name for p in paths}, {'ci.yml', 'freshness.yml', 'release.yml'})
        for path in paths:
            with self.subTest(path=path.name):
                data = load(path)
                self.assertEqual(data['permissions'], {'contents': 'read'})
                self.assertEqual(len(data['jobs']), 1)
                job = next(iter(data['jobs'].values()))
                self.assertNotIn('uses', job)
                self.assertNotIn('container', job)
                self.assertNotIn('services', job)
                steps = job['steps']
                self.assertEqual(steps[0]['uses'], 'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1')
                self.assertEqual(steps[0]['with']['persist-credentials'], 'false')
                self.assertEqual(steps[1], {'run': 'scripts/install_python_tools.sh'})
                self.assertEqual(steps[2], {'run': '.local/check-tools/bin/python3 scripts/workflow_policy.py'})
                self.assertLessEqual(int(job['timeout-minutes']), 15)

    def test_only_monitored_checkout_can_execute_in_public_workflows(self):
        from copy import deepcopy
        data = load(ROOT / '.github/workflows/ci.yml')
        sha = json.loads((ROOT / 'docs/upstream-lock.json').read_bytes())['github_commits']['actions/checkout']
        public_actions(data, sha)
        for change in (
            lambda jobs, steps: steps.append({'uses': 'unreviewed/action@' + sha}),
            lambda jobs, steps: steps.append({'Uses': 'actions/upload-artifact@' + sha}),
            lambda jobs, steps: steps[0].update(uses='actions/checkout@' + '0' * 40),
            lambda jobs, steps: steps[0]['with'].update(repository='other/project'),
            lambda jobs, steps: steps[0]['with'].update({'persist-credentials': 'true'}),
            lambda jobs, steps: steps[0].update({'if': 'false'}),
            lambda jobs, steps: steps.pop(2),
            lambda jobs, steps: jobs.update(extra=jobs['checks']),
            lambda jobs, steps: jobs['checks'].update(services={}),
        ):
            jobs = deepcopy(data['jobs'])
            change(jobs, jobs['checks']['steps'])
            with self.assertRaises(ValueError):
                public_actions({'jobs': jobs}, sha)
