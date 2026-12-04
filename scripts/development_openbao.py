"""Upstream bundled-library risks for disposable fixtures, never clean admission.

The ordinary scanner and production policy remain unchanged. Explicit development
assembly may use the same accepted upstream-library boundary.
There is no environment override, arbitrary image fallback or scanner-error waiver.
"""
import hashlib
import json
import re
from advisory_review import disposition
from advisory_evidence import verified_reviews
from image_evidence import evidence_transaction
import image_gate as gate
from openbao_image import artifact, binding, pins

SCOPE = 'disposable-development-fixture'
POLICY = gate.ROOT / 'deploy/podman/openbao-development-risk.json'


def bundled_go(component):
    """Only inventory attributed to the pinned upstream Go binary, not OS APKs."""
    return (component.get('type') == 'library' and bool(component.get('name'))
            and bool(component.get('version'))
            and isinstance(component.get('purl'), str) and component['purl'].startswith('pkg:golang/')
            and any(item.get('name') == 'aquasecurity:trivy:PkgType' and item.get('value') == 'gobinary'
                    for item in component.get('properties', [])))


def accepted(report, image, policy, reviews, blocking, service='openbao-wolfi'):
    lock = pins()
    if (policy.get('schema') != 3 or policy.get('scope') != SCOPE
            or policy.get('status') != 'accepted-risk-not-clean'
            or policy.get('upstream_image') != lock['upstream']['image']
            or policy.get('base_image') != lock['base']['image']
            or policy.get('binary_sha256') != lock['binary_sha256']
            or service not in {'openbao', 'openbao-wolfi'}
            or (service == 'openbao' and image != lock['upstream']['image'] and
                not re.fullmatch(r'sha256:[0-9a-f]{64}', image))
            or not policy.get('approved_by') or not policy.get('approved_on')
            or not policy.get('reason') or not policy.get('follow_up')
            or policy.get('accepted_components') != 'upstream-bundled-go-libraries'
            or report.get('metadata', {}).get('component', {}).get('name') != f'runasmidja/{service}@{image}'):
        raise RuntimeError('Development risk scope/image/approval rejected')
    components = {}
    bundled = set()
    for item in report['components']:
        ref = item.get('bom-ref')
        if not ref or ref in components:
            raise RuntimeError('Ambiguous development inventory')
        components[ref] = (item.get('name'), item.get('version'))
        if bundled_go(item):
            bundled.add(ref)
    admitted = []
    seen = set()
    for finding in report.get('vulnerabilities', []):
        identity = finding.get('id')
        if not identity or identity in seen:
            raise RuntimeError('Ambiguous development advisory')
        seen.add(identity)
        if disposition(finding, image, reviews, components) != 'blocked':
            continue
        affected = finding.get('affects', [])
        if not affected or any(item.get('ref') not in bundled for item in affected):
            raise RuntimeError('Finding is not confined to upstream bundled Go libraries')
        if any(rating.get('severity', 'unknown').lower() not in
               {'unknown', 'info', 'none', 'low', 'medium', 'high', 'critical'}
               for rating in finding.get('ratings', [])):
            raise RuntimeError('Malformed development finding severity')
        admitted.append(identity)
    if not admitted or len(admitted) != blocking:
        raise RuntimeError('Development scan/result mismatch')
    return sorted(admitted)


def admit_scan(service, image, result):
    """Call only after provenance/archive checks and this exact successful scan."""
    if result.clean:
        return
    with evidence_transaction(gate.EVIDENCE, service, image) as transaction:
        report = transaction.read(result.snapshot)
    raw = POLICY.read_bytes()
    policy = json.loads(raw)
    reviews = verified_reviews(json.loads(
        (gate.ROOT / 'deploy/podman/advisory-reviews.json').read_text()), gate.ROOT)
    findings = accepted(report, image, policy, reviews, result.blocking, service)
    print(json.dumps({'scope': SCOPE, 'status': 'accepted-risk-not-clean',
        'image': image, 'scan': result.snapshot.name,
        'policy_sha256': hashlib.sha256(raw).hexdigest(), 'findings': findings}, sort_keys=True), flush=True)


def verify_openbao(image):
    """Verify fresh exact-archive evidence; only the fixture selector uses this policy."""
    lock = pins()
    publisher = {'platform': 'linux/amd64', 'openbao': lock['upstream'], 'wolfi-base': lock['base']}
    with artifact(image) as (_, archive):
        for service in ('openbao', 'wolfi-base'):
            gate.provenance(service, publisher[service]['image'], publisher, gate.tool('cosign'))
        result = gate.scan('openbao-wolfi', image, gate.tool('trivy'), archive=archive,
                           archive_check=lambda: binding(archive, image))
        admit_scan('openbao-wolfi', image, result)
