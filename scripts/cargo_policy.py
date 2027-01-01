"""Reviewed Cargo declarations and resolved profiles; never infer no_std from text."""
import json
import os
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILES = {'no-alloc': 0, 'alloc': 1, 'std': 2}


def compiler_environment():
    env = dict(os.environ)
    env["RUSTUP_TOOLCHAIN"] = tomllib.loads((ROOT / "rust-toolchain.toml").read_text())["toolchain"]["channel"]
    return env


def metadata(root, *flags):
    result = subprocess.run(['cargo', 'metadata', '--format-version', '1', '--locked',
                             '--offline', *flags], cwd=root, capture_output=True,
                            text=True, timeout=120, check=True, env=compiler_environment())
    if len(result.stdout) > 16 * 1024 * 1024:
        raise ValueError('Cargo metadata exceeds reviewed budget')
    return json.loads(result.stdout)


def relative(root, value):
    return Path(value).resolve().relative_to(Path(root).resolve()).as_posix()


def declarations(root, package):
    rows = []
    for dep in package['dependencies']:
        rows.append({key: dep.get(key) for key in ('name', 'rename', 'kind', 'target',
                    'optional', 'uses_default_features', 'features', 'req', 'source')})
        rows[-1]['path'] = relative(root, dep['path']) if dep.get('path') else None
        rows[-1]['features'] = sorted(rows[-1]['features'])
    return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True))


def validate(root, data, policy):
    if type(policy.get('schema')) is not int or policy['schema'] != 1 or set(policy) != {'schema', 'packages'}:
        raise ValueError('Cargo admission policy schema mismatch')
    admitted = policy['packages']
    if not isinstance(admitted, dict) or not 1 <= len(admitted) <= 128:
        raise ValueError('Cargo package budget/schema rejected')
    packages = data['packages']
    by_id = {p['id']: p for p in packages}
    keys = {p['id']: p['name'] + '@' + p['version'] for p in packages}
    if len(by_id) != len(packages) or len(admitted) != len(packages) or set(keys.values()) != set(admitted):
        raise ValueError('Cargo graph differs from explicitly reviewed packages')
    workspace = tomllib.loads((Path(root) / 'Cargo.toml').read_text())
    if workspace['workspace'].get('resolver') != '3':
        raise ValueError('workspace must use resolver 3')
    if workspace['workspace'].get('lints', {}).get('rust', {}).get('unsafe_code') != 'forbid':
        raise ValueError('workspace unsafe_code must be forbid')
    release = workspace.get('profile', {}).get('release', {})
    if (release.get('overflow-checks') is not True or release.get('panic') != 'abort'
            or release.get('trim-paths') != 'all' or release.get('strip') != 'symbols'
            or 'package' in release or 'inherits' in release):
        raise ValueError('Unreviewed release safety or path-disclosure profile')
    for p in packages:
        rule = admitted[keys[p['id']]]
        if set(rule) != {'profile', 'path', 'source', 'features', 'dependencies', 'build_script'}:
            raise ValueError('package rule schema mismatch')
        if rule['profile'] not in PROFILES:
            raise ValueError('unknown package profile')
        if len(p['dependencies']) > 256 or len(p['features']) > 128:
            raise ValueError('Cargo dependency/feature budget exceeded')
        if p['features'] != rule['features'] or declarations(root, p) != rule['dependencies']:
            raise ValueError('unreviewed dependency or feature declaration: ' + p['name'])
        if p['source'] != rule['source']:
            raise ValueError('unreviewed package source')
        if p['source'] is None:
            if p.get('edition') != '2024':
                raise ValueError('First-party crates must use edition 2024')
            manifest = Path(p['manifest_path'])
            if relative(root, manifest.parent) != rule['path']:
                raise ValueError('first-party path is outside reviewed ownership')
            manifest_data = tomllib.loads(manifest.read_text())
            if manifest_data.get('lints') != {'workspace': True}:
                raise ValueError('every first-party package must inherit workspace lints')
            if manifest_data.get('package', {}).get('publish') is not False:
                raise ValueError('first-party publishing must remain disabled')
        elif rule['path'] is not None:
            raise ValueError('registry package cannot masquerade as a local path')
        has_build = any('custom-build' in target['kind'] for target in p['targets'])
        if type(rule['build_script']) is not bool or has_build != rule['build_script']:
            raise ValueError('unreviewed build script')
        # Every declaration, including inactive target/optional edges, has a
        # reviewed recipient. Host tools require a separate explicit future seam.
        for dep in p['dependencies']:
            candidates = [q for q in packages if q['name'] == dep['name'] and
                          (not dep.get('path') or Path(q['manifest_path']).parent.resolve() == Path(dep['path']).resolve())]
            if not candidates:
                raise ValueError('dependency recipient is not admitted')
            for q in candidates:
                if PROFILES[admitted[keys[q['id']]]['profile']] > PROFILES[rule['profile']]:
                    raise ValueError('dependency crosses portable profile: ' + p['name'])
    nodes = data.get('resolve', {}).get('nodes', [])
    if len(nodes) != len(by_id) or {n['id'] for n in nodes} != set(by_id):
        raise ValueError('incomplete resolved Cargo graph')
    for node in nodes:
        p = by_id[node['id']]
        if not set(node['features']).issubset(p['features']):
            raise ValueError('unreviewed resolved feature')
        for dep in node['deps']:
            if dep['pkg'] not in by_id:
                raise ValueError('unknown resolved dependency')
            source_profile = admitted[keys[node['id']]]['profile']
            target_profile = admitted[keys[dep['pkg']]]['profile']
            if PROFILES[target_profile] > PROFILES[source_profile]:
                raise ValueError('resolved graph crosses portable profile')


def check(root=ROOT):
    policy = json.loads((Path(root) / 'docs/cargo-policy.json').read_text())
    validate(root, metadata(root, '--all-features'), policy)
    print('Reviewed Cargo declarations/resolved graph: PASS')


if __name__ == '__main__':
    check()
