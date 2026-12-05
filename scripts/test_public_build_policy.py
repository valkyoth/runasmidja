"""Public checks stay credential-free even if a job overrides workflow defaults."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from public_build_policy import cargo_file, public_workflow


class PublicBuildPolicyTests(unittest.TestCase):
    def test_job_permissions_and_pr_contexts(self):
        safe = {'permissions': {'contents': 'read'}, 'on': {'pull_request': {}},
                'jobs': {'checks': {'runs-on': 'ubuntu-latest'}}}
        public_workflow(safe)
        for override in ({'permissions': {'id-token': 'write'}}, {'environment': 'release'},
                         {'Permissions': {'id-token': 'write'}}, {'Environment': 'release'},
                         {'uses': 'other/workflow'}, {'runs-on': 'self-hosted'},
                         {'env': {'TOKEN': "${{ toJSON(sEcReTs) }}"}}):
            with self.assertRaises(ValueError):
                public_workflow({**safe, 'jobs': {'test': {**safe['jobs']['checks'], **override}}})
        with self.assertRaises(ValueError):
            public_workflow({**safe, 'on': {'pull_request_target': {}}})

    def test_cargo_credentials_rejected_without_echoing_content(self):
        with TemporaryDirectory() as folder:
            for name, data in [('credentials', ''), ('credentials.toml', ''),
                              ('config', '[registries.test]\ntoken="synthetic-marker"'),
                              ('config.toml', '[env]\nCARGO_REGISTRY_TOKEN="synthetic-marker"')]:
                path = Path(folder) / name
                path.write_text(data)
                with self.assertRaises(ValueError) as caught:
                    cargo_file(path)
                self.assertNotIn('synthetic-marker', str(caught.exception))
            path.write_text('[build]\njobs=1\n')
            cargo_file(path)
