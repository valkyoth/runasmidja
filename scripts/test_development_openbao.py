"""Bundled-library acceptance remains visible and cannot waive OS or trust failures."""
import io
import json
import tempfile
import unittest
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch
import development_openbao as dev
import image_gate as gate
from image_evidence import evidence_transaction, ScanResult


def fixture():
    policy = json.loads(dev.POLICY.read_text())
    image = 'sha256:fixture-assembly'
    components = [{'bom-ref': 'go', 'type': 'library', 'name': 'stdlib', 'version': 'v1.27.1',
                   'purl': 'pkg:golang/stdlib@v1.27.1',
                   'properties': [{'name': 'aquasecurity:trivy:PkgType', 'value': 'gobinary'}]}]
    findings = [{'id': f'CVE-fixture-{n}', 'ratings': [{'severity': 'high'}],
                 'affects': [{'ref': 'go'}]} for n in range(7)]
    report = {'bomFormat': 'CycloneDX', 'metadata': {'component': {'name': f'runasmidja/openbao-wolfi@{image}'}},
              'components': components, 'vulnerabilities': findings}
    return policy, image, report


class DevelopmentRiskTests(unittest.TestCase):
    def test_runtime_acceptance_requires_explicit_development_local_bao(self):
        from contextlib import ExitStack
        image = 'sha256:' + 'a' * 64
        images = {'openbao': image, 'postgres': 'pg', 'valkey': 'cache'}
        policy = {'openbao': {'method': 'local-build'},
                  'postgres': {'method': 'signed-index'}, 'valkey': {'method': 'signed-index'}}
        @contextmanager
        def artifact(_):
            yield image, Path('/fixture/archive')
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            stack.enter_context(patch.object(gate, 'EVIDENCE', Path(folder)))
            stack.enter_context(patch('stack_common.INSTANCE', 'v050-current'))
            stack.enter_context(patch('valkey_image.admission_policy', return_value=policy))
            stack.enter_context(patch('openbao_image.admission_policy', return_value=policy))
            stack.enter_context(patch('openbao_image.artifact', artifact))
            stack.enter_context(patch.object(gate, 'provenance'))
            stack.enter_context(patch.object(gate, 'tool', return_value='tool'))
            scan = stack.enter_context(patch.object(gate, 'scan'))
            accept = stack.enter_context(patch.object(dev, 'admit_scan'))
            stack.enter_context(redirect_stdout(io.StringIO()))
            scan.side_effect = lambda service, *_args, **_kw: ScanResult(
                service != 'openbao', int(service == 'openbao'), Path('snapshot'))
            with self.assertRaises(RuntimeError): gate.verify_images(images)
            accept.assert_not_called()
            gate.verify_images(images, development=True)
            accept.assert_called_once()
            accept.reset_mock()
            with patch('stack_common.INSTANCE', 'another-private-fixture'):
                gate.verify_images(images, development=True)
            accept.assert_called_once()
            accept.reset_mock()
            policy['openbao']['method'] = 'signed-index'
            with self.assertRaises(RuntimeError): gate.verify_images(images, development=True)
            accept.assert_not_called()
            policy['openbao']['method'] = 'local-build'
            scan.side_effect = lambda service, *_args, **_kw: ScanResult(
                service != 'postgres', int(service == 'postgres'), Path('snapshot'))
            with self.assertRaises(RuntimeError): gate.verify_images(images, development=True)
            accept.assert_not_called()
            scan.side_effect = RuntimeError('scanner unavailable')
            with self.assertRaisesRegex(RuntimeError, 'scanner unavailable'):
                gate.verify_images(images, development=True)
            accept.assert_not_called()

    def test_runtime_report_binds_service_and_local_image(self):
        policy, _, report = fixture()
        image = 'sha256:' + 'a' * 64
        report['metadata']['component']['name'] = f'runasmidja/openbao@{image}'
        self.assertEqual(len(dev.accepted(report, image, policy, [], 7, 'openbao')), 7)
        with self.assertRaises(RuntimeError):
            dev.accepted(report, 'arbitrary', policy, [], 7, 'openbao')

    def test_cached_development_receipt_cannot_satisfy_strict_build(self):
        import build_openbao_image as build
        from custody import replace_private
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(build, 'STATE', Path(folder)), \
                patch.object(build, 'require_rootless'), \
                patch.object(build, '_validate_image'), \
                patch.object(build, '_build_locked') as rebuild:
            for admission in ['development', None, 'strict']:
                replace_private(Path(folder) / 'receipt.json', json.dumps({
                    'image': 'sha256:fixture', 'admission': admission}))
                build.build(if_missing=True, development=True)
                if admission == 'strict':
                    build.build(if_missing=True)
                else:
                    with self.assertRaisesRegex(RuntimeError, 'Development receipt'):
                        build.build(if_missing=True)
            rebuild.assert_not_called()

    def test_build_profile_cannot_waive_base_scan_or_strict_mode(self):
        import build_openbao_image as build
        with patch.object(dev, 'admit_scan') as acceptance:
            for service in ['openbao', 'openbao-wolfi']:
                with self.assertRaises(RuntimeError):
                    build.admit(service, 'fixture', (False, 7), False)
                acceptance.assert_not_called()
                build.admit(service, 'fixture', (False, 7), True)
                acceptance.assert_called_once_with(service, 'fixture', (False, 7))
                acceptance.reset_mock()
            with self.assertRaises(RuntimeError):
                build.admit('wolfi-base', 'fixture', (False, 1), True)
            acceptance.assert_not_called()
            acceptance.side_effect = RuntimeError('rejected')
            with self.assertRaisesRegex(RuntimeError, 'rejected'):
                build.admit('openbao-wolfi', 'fixture', (False, 7), True)

    def test_new_and_changed_bundled_findings_remain_visible_not_blocking_development(self):
        policy, image, report = fixture()
        for severity in ['high', 'critical', 'unknown']:
            report['vulnerabilities'][0]['id'] = 'CVE-new-upstream-library'
            report['vulnerabilities'][0]['ratings'] = [{'severity': severity}]
            before = deepcopy(report)
            self.assertIn('CVE-new-upstream-library', dev.accepted(report, image, policy, [], 7))
            self.assertEqual(report, before)

    def test_exact_findings_remain_affected_and_improvements_need_no_extra_waiver(self):
        policy, image, report = fixture()
        before = deepcopy(report)
        expected = sorted(item['id'] for item in report['vulnerabilities'])
        self.assertEqual(dev.accepted(report, image, policy, [], 7), expected)
        self.assertEqual(report, before)
        report['vulnerabilities'].pop()
        self.assertEqual(len(dev.accepted(report, image, policy, [], 6)), 6)
        report['vulnerabilities'][0]['ratings'] = []
        self.assertEqual(len(dev.accepted(report, image, policy, [], 6)), 6)

    def test_policy_scope_identity_and_approval_mutations_reject(self):
        policy, image, report = fixture()
        for field, value in [('schema', 1), ('scope', 'production'), ('upstream_image', 'another'),
                             ('base_image', 'another'), ('binary_sha256', 'another'),
                             ('status', 'not_affected'), ('approved_by', ''), ('approved_on', ''),
                             ('reason', ''), ('follow_up', ''), ('accepted_components', 'all')]:
            changed = {**policy, field: value}
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                dev.accepted(report, image, changed, [], 7)
        with self.assertRaises(RuntimeError): dev.accepted(report, 'another', policy, [], 7)
        for count in [0, 6, 8]:
            with self.assertRaises(RuntimeError): dev.accepted(report, image, policy, [], count)

    def test_os_mixed_unclassified_and_ambiguous_findings_reject(self):
        policy, image, original = fixture()
        for attack in ['os', 'mixed', 'unknown-rating', 'no-affected', 'wrong-component',
                       'unclassified', 'duplicate-advisory', 'duplicate-component', 'wrong-image']:
            report = deepcopy(original)
            first = report['vulnerabilities'][0]
            if attack in ('os', 'mixed'):
                report['components'].append({'bom-ref': 'os', 'type': 'library', 'name': 'glibc',
                    'version': '2.44', 'purl': 'pkg:apk/wolfi/glibc@2.44'})
                first['affects'] = ([{'ref': 'go'}] if attack == 'mixed' else []) + [{'ref': 'os'}]
            elif attack == 'unknown-rating': first['ratings'] = [{'severity': 'unexpected'}]
            elif attack == 'no-affected': first['affects'] = []
            elif attack == 'wrong-component': first['affects'][0]['ref'] = 'not-in-inventory'
            elif attack == 'unclassified': report['components'][0]['properties'] = []
            elif attack == 'duplicate-advisory': report['vulnerabilities'].append(first)
            elif attack == 'duplicate-component': report['components'].append(report['components'][0])
            else: report['metadata']['component']['name'] = 'another'
            with self.subTest(attack=attack), self.assertRaises(RuntimeError):
                dev.accepted(report, image, policy, [], 7)

    def test_fresh_bound_scan_is_required_and_retained_without_reclassification(self):
        policy, image, report = fixture()
        active = []
        @contextmanager
        def artifact(identity):
            active.append(identity)
            try: yield identity, Path('/fixture/archive')
            finally: active.pop()
        with tempfile.TemporaryDirectory() as folder, patch.object(gate, 'EVIDENCE', Path(folder)), \
                patch.object(dev, 'artifact', artifact), patch.object(dev, 'binding', return_value='digest'), \
                patch.object(gate, 'provenance') as provenance, patch.object(gate, 'tool', return_value='tool'):
            snapshots = []
            def scan(service, identity, scanner, **kwargs):
                self.assertEqual((service, identity, active), ('openbao-wolfi', image, [image]))
                self.assertEqual(kwargs['archive'], Path('/fixture/archive'))
                self.assertEqual(kwargs['archive_check'](), 'digest')
                with evidence_transaction(Path(folder), service, image) as transaction:
                    snapshot = transaction.publish(report)
                snapshots.append(snapshot)
                return ScanResult(False, 7, snapshot)
            output = io.StringIO()
            with patch.object(gate, 'scan', side_effect=scan), redirect_stdout(output):
                dev.verify_openbao(image)
            admitted = json.loads(output.getvalue())
            self.assertEqual(admitted['scope'], dev.SCOPE)
            self.assertEqual(admitted['status'], 'accepted-risk-not-clean')
            self.assertEqual(len(admitted['findings']), 7)
            self.assertEqual(json.loads(snapshots[0].read_text()), report)
            self.assertEqual(provenance.call_count, 2)
            for cause in ('scanner', 'signature'):
                output = io.StringIO()
                with patch.object(gate, 'scan', side_effect=RuntimeError('scanner')) as scanning, \
                        patch.object(gate, 'provenance', side_effect=RuntimeError('signature') if cause == 'signature' else None), \
                        redirect_stdout(output), self.assertRaisesRegex(RuntimeError, cause):
                    dev.verify_openbao(image)
                self.assertEqual(output.getvalue(), '')
                if cause == 'signature': scanning.assert_not_called()
            # A genuinely clean fresh scan does not need or read a risk policy.
            with patch.object(gate, 'scan', return_value=ScanResult(True, 0, Path('unused'))), \
                    patch.object(dev, 'POLICY', Mock(read_bytes=Mock(side_effect=AssertionError('policy read')))):
                dev.verify_openbao(image)
        self.assertEqual(active, [])



if __name__ == '__main__': unittest.main()
