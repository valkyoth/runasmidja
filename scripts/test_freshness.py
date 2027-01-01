"""Registry ordering, prerelease and yanked-version rejection."""
import unittest
from check_freshness import crate_version, postgres_version

class FreshnessTests(unittest.TestCase):
    def test_highest_stable_non_yanked(self):
        data = {'versions': [{'num': n, 'yanked': n == '3.0.0'} for n in
                             ('2.0.0', '9.0.0-beta.1', '3.0.0', '2.10.0', '2.9.0')]}
        self.assertEqual(crate_version(data), '2.10.0')
    def test_unavailable_stable_fails(self):
        with self.assertRaises(ValueError):
            crate_version({'versions': [{'num': '1.0.0-rc.1', 'yanked': False}]})

    def test_postgres_beta_rc_ga_and_patch_order(self):
        self.assertEqual(postgres_version('/ftp/source/v19beta4/ /ftp/source/v19beta3/'), '19beta4')
        self.assertEqual(postgres_version('/ftp/source/v19beta4/ /ftp/source/v19rc1/'), '19rc1')
        self.assertEqual(postgres_version('/ftp/source/v19rc2/ /ftp/source/v19/ /ftp/source/v19.1/'), '19.1')
    def test_postgres_empty_source_fails(self):
        with self.assertRaises(ValueError):
            postgres_version('<html>missing</html>')

    def test_postgres_relative_directory_links(self):
        self.assertEqual(postgres_version('<a href="v19beta4/">v19beta4</a>'), '19beta4')

    def test_openbao_packaging_cannot_lag_monitored_sources(self):
        import copy
        import json
        import tempfile
        from pathlib import Path
        from check_freshness import ROOT, check_openbao_packaging
        check_openbao_packaging(ROOT)
        names = ('deploy/podman/openbao/image.lock.json', 'deploy/podman/image-policy.json',
                 'docs/upstream-lock.json')
        originals = {name:json.loads((ROOT/name).read_text()) for name in names}
        for key in ('upstream', 'base', 'version'):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as folder:
                root = Path(folder); data = copy.deepcopy(originals)
                data[names[0]][key] = 'drift'
                for name, value in data.items():
                    (root/name).parent.mkdir(parents=True, exist_ok=True)
                    (root/name).write_text(json.dumps(value))
                with self.assertRaises(RuntimeError): check_openbao_packaging(root)

    def test_python_tool_version_needs_explicit_empty_advisories(self):
        from check_freshness import python_release
        self.assertEqual(python_release({'info': {'version': '6.0.3'}, 'vulnerabilities': []}), '6.0.3')
        for advisories in (None, {}, '', [{'id': 'PYSEC-example'}]):
            with self.assertRaises(ValueError):
                python_release({'info': {'version': '6.0.3'}, 'vulnerabilities': advisories})
        with self.assertRaises(ValueError):
            python_release({'info': {'version': '6.0.3'}})
        for version in (None, '6.0.4rc1', ''):
            with self.assertRaises(ValueError):
                python_release({'info': {'version': version}, 'vulnerabilities': []})


class ArtifactFreshnessTests(unittest.TestCase):
    def test_tool_digest_must_match_one_stable_non_yanked_release(self):
        from freshness_sources import crate_checksum
        item = {'num': '1.2.3', 'checksum': 'a' * 64, 'yanked': False}
        self.assertEqual(crate_checksum({'versions': [item]}, '1.2.3'), item['checksum'])
        for versions in ([], [item, item], [{**item, 'yanked': True}], [{**item, 'checksum': 'invalid'}]):
            with self.assertRaises(ValueError):
                crate_checksum({'versions': versions}, '1.2.3')

    def test_exact_published_wheels_exclude_yanked_and_source_archives(self):
        from freshness_sources import check_wheels
        digest = '0' * 64
        wheel = {'digests': {'sha256': digest}, 'packagetype': 'bdist_wheel', 'yanked': False}
        data = {'info': {'version': '2.0.0'}, 'urls': [wheel, {**wheel, 'packagetype': 'sdist'},
                                                       {**wheel, 'yanked': True}]}
        lock = f'PyYAML==2.0.0 \\\n    --hash=sha256:{digest}\n'
        self.assertTrue(check_wheels(lock, data))
        for changed in (lock.replace(digest, '1' * 64), lock + '--index-url https://invalid.example/\n',
                        lock.replace('2.0.0', '2.0.1'), lock.splitlines()[0]):
            self.assertFalse(check_wheels(changed, data))
        for wheels in ([], [wheel, wheel], [{**wheel, 'digests': {'sha256': 'x'}}]):
            with self.assertRaises(ValueError):
                check_wheels(lock, {**data, 'urls': wheels})

    def test_release_ref_must_resolve_to_exact_commit(self):
        from freshness_sources import tag_commit
        import json
        from unittest.mock import Mock
        target = {'type': 'commit', 'sha': '1' * 40}
        tag = {'type': 'tag', 'sha': '2' * 40}
        ref = {'ref': 'refs/tags/v1.2.3', 'object': tag}
        annotation = {'tag': 'v1.2.3', 'sha': tag['sha'], 'object': target}
        def verify(*records):
            return tag_commit(Mock(side_effect=[json.dumps(r) for r in records]), 'actions/checkout', 'v1.2.3')
        self.assertEqual(verify({**ref, 'object': target}), target['sha'])
        self.assertEqual(verify(ref, annotation), target['sha'])
        for records in [({**ref, 'ref': 'refs/tags/v1.2.4'},), (ref, {**annotation, 'tag': 'other'}),
                        (ref, {**annotation, 'sha': '0' * 40}), (ref, {**annotation, 'object': tag}),
                        ({**ref, 'object': {**target, 'sha': 'invalid'}},)]:
            with self.assertRaises(ValueError):
                verify(*records)

    def test_drift_between_discovery_configuration_and_actual_inputs(self):
        from check_freshness import ROOT
        from freshness_sources import local_bindings
        from unittest.mock import patch
        from pathlib import Path
        import json
        metadata = json.loads((ROOT / 'docs/upstream-lock.json').read_bytes())
        tags = local_bindings(ROOT, metadata)
        self.assertEqual(set(tags), {'openbao', 'valkey', 'wolfi-base', 'probe-base', 'fluxheim'})
        original = Path.read_bytes
        for path, key in [('deploy/podman/images.json', 'valkey'), ('deploy/podman/image-tags.json', 'probe-base'),
                          ('deploy/podman/postgres/source.lock.json', 'checksum_source'),
                          ('deploy/podman/image-tags.json', 'fluxheim'),
                          *(('deploy/podman/fluxheim/image.lock.json', key)
                            for key in ('version', 'variant', 'revision', 'image')),
                          ('scripts/image-tools.lock.json', 'cosign')]:
            def drift(current):
                raw = original(current)
                if current != ROOT / path:
                    return raw
                data = json.loads(raw)
                if key == 'cosign':
                    data[key]['version'] = '0.1.0'
                else:
                    data[key] = 'drift'
                return json.dumps(data).encode()
            with self.subTest(path=path), patch.object(Path, 'read_bytes', drift), self.assertRaises(ValueError):
                local_bindings(ROOT, metadata)

    def test_tool_removal_duplicate_or_partial_line_blocks_release(self):
        from check_freshness import ROOT
        from freshness_sources import ci_tools
        lock = (ROOT / 'scripts/ci-tools.lock').read_text()
        self.assertEqual(len(ci_tools(lock)), 3)
        for changed in ('', lock.rstrip(), lock + lock, lock.split('\n', 1)[1],
                        lock.replace('cargo-deny', 'cargo-other'), lock[:-3] + 'zz\n'):
            with self.assertRaises(ValueError):
                ci_tools(changed)

    def test_monitored_publisher_and_optional_adapters_cannot_disappear(self):
        from check_freshness import ROOT
        from freshness_sources import local_bindings
        import json
        meta = json.loads((ROOT / 'docs/upstream-lock.json').read_text())
        for key in ('optional_github_releases', 'github_commits', 'github_releases', 'openbao_sdk_crate'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                local_bindings(ROOT, {**meta, key: {}})

    def test_parser_version_must_match_installer_runtime_and_inventory(self):
        from check_freshness import ROOT
        from freshness_sources import parser_binding
        from pathlib import Path
        import json
        import tempfile
        import shutil
        paths = ('scripts/python-tools.lock', 'scripts/workflow_yaml.py', 'sbom/workflow-tooling.cdx.json')
        data = json.loads((ROOT / paths[-1]).read_text())
        version = data['metadata']['component']['version']
        original = data['components'][0]['version']
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in paths:
                (root / name).parent.mkdir(exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            self.assertEqual(parser_binding(root, version), original)
            with self.assertRaises(ValueError):
                parser_binding(root, '0.0.0')
            for name in paths:
                (root / name).write_text((ROOT / name).read_text().replace(original, '0.0.0'))
                with self.assertRaises(ValueError):
                    parser_binding(root, version)
                shutil.copyfile(ROOT / name, root / name)
