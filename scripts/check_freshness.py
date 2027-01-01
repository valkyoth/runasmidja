#!/usr/bin/env python3
"""Fail on upstream drift or unavailable metadata; never auto-admit new code."""
import argparse
from strict_json import parse_json
import re
import tomllib
import urllib.request
from pathlib import Path
from process_limits import run_bounded
from freshness_sources import ci_tools, crate_checksum, local_bindings, tag_commit, check_wheels

ROOT = Path(__file__).resolve().parent.parent

def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'runasmidja-freshness/0.1 (https://github.com/valkyoth/runasmidja)'})
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise ValueError('metadata too large')
        return raw

def crate_version(data):
    # Explicit stable-only selection, independent of registry ordering.
    versions = []
    for item in data['versions']:
        value = item['num']
        if type(item.get('yanked')) is not bool or not isinstance(value, str):
            raise ValueError('Missing registry version or withdrawal status')
        if not item['yanked'] and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', value):
            versions.append(value)
    if not versions:
        raise ValueError('no non-yanked stable release')
    return max(versions, key=lambda value: tuple(int(part) for part in value.split('.')))

def python_release(data):
    """Require explicit upstream advisory inventory as well as release identity."""
    if data.get('vulnerabilities') != []:
        raise ValueError('Python tool advisory inventory missing or nonempty')
    version = data['info']['version']
    if not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Python tool release version malformed')
    return version


def target_test_wheel(lock, data):
    pin = re.fullmatch(r'unicorn==(\d+\.\d+\.\d+) --hash=sha256:([a-f0-9]{64})\n?', lock)
    if pin is None or pin[1] != python_release(data):
        return False
    return any(file['packagetype'] == 'bdist_wheel' and file['yanked'] is False
               and file['digests']['sha256'] == pin[2] for file in data['urls'])


def browser_driver(root):
    return node_tool(root, 'browser-driver', 'playwright-core')


def node_tool(root, location, name):
    if (location, name) not in [('browser-driver', 'playwright-core'), ('reference-driver', 'acorn')]:
        raise ValueError('Unreviewed Node tool')
    folder = root / 'tests' / location
    project = parse_json((folder / 'package.json').read_text())
    lock = parse_json((folder / 'package-lock.json').read_text())
    release = parse_json(fetch(f'https://registry.npmjs.org/{name}/latest'))
    version = release['version']
    driver = lock['packages']['node_modules/' + name]
    expected = {name: version}
    return bool(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version)
                and not release.get('deprecated') and not release.get('dependencies')
                and project.get('private') is True and lock['lockfileVersion'] == 3
                and set(lock['packages']) == {'', 'node_modules/' + name}
                and project['dependencies'] == lock['packages']['']['dependencies'] == expected
                and driver['version'] == version
                and driver['resolved'] == release['dist']['tarball']
                == f'https://registry.npmjs.org/{name}/-/{name}-{version}.tgz'
                and re.fullmatch(r'sha512-[a-zA-Z0-9+/]{86}==', driver['integrity'])
                and driver['integrity'] == release['dist']['integrity'])


def postgres_version(document):
    versions = set(re.findall(r'\bv(19(?:\.\d+|beta\d+|rc\d+)?)/', document))
    if not versions:
        raise ValueError('PostgreSQL 19 release absent from official source directory')
    def order(version):
        if 'beta' in version:
            return (0, int(version.split('beta')[1]))
        if 'rc' in version:
            return (1, int(version.split('rc')[1]))
        return (2, int(version.split('.')[1]) if '.' in version else 0)
    return max(versions, key=order)

def check_openbao_packaging(root):
    lock = parse_json((root / 'deploy/podman/openbao/image.lock.json').read_text())
    policy = parse_json((root / 'deploy/podman/image-policy.json').read_text())
    metadata = parse_json((root / 'docs/upstream-lock.json').read_text())
    if (lock['upstream'] != policy['openbao'] or lock['base'] != policy['wolfi-base'] or
            'v' + lock['version'] != metadata['github_releases']['openbao/openbao']):
        raise RuntimeError('OpenBao packaging pins drifted from monitored upstream/base')


def github_identity_current():
    from build_identity import GITHUB, REPOSITORY, role
    claims = role('registry')['bound_claims']
    repo = parse_json(fetch('https://api.github.com/repos/' + REPOSITORY))
    provider = parse_json(fetch(GITHUB + '/.well-known/openid-configuration'))
    return (repo['full_name'] == REPOSITORY and str(repo['id']) == claims['repository_id']
            and str(repo['owner']['id']) == claims['repository_owner_id']
            and provider['issuer'] == GITHUB and provider['jwks_uri'] == GITHUB + '/.well-known/jwks'
            and 'RS256' in provider['id_token_signing_alg_values_supported']
            and set(claims).issubset(provider['claims_supported']))


def release_tag(repository):
    record = parse_json(fetch(f'https://api.github.com/repos/{repository}/releases/latest'))
    tag = record['tag_name']
    if (record.get('draft') is not False or record.get('prerelease') is not False
            or not isinstance(tag, str) or not re.fullmatch(r'v?[0-9]+\.[0-9]+\.[0-9]+', tag)):
        raise ValueError('Expected a published stable release')
    return tag


def references(tags, compare, *, code_only):
    if code_only:
        print('Image registry metadata skipped by --code-only')
        return
    for name, (tag, expected) in tags.items():
        compare(name + ' image digest', expected, lambda tag=tag: run_bounded(
            'skopeo', 'inspect', '--no-tags', '--format', '{{.Digest}}', 'docker://' + tag,
            timeout=30, output_limit=65536).stdout.strip())


def hosted(compare, root=ROOT):
    from hosted_cargo import direct, graph
    locked, _, _ = graph(root)
    for name, version in direct(root).items():
        def latest(name=name):
            data = parse_json(fetch(f'https://crates.io/api/v1/crates/{name}'))
            current = crate_version(data)
            return current, crate_checksum(data, current)
        compare('Hosted ' + name, (version, locked[name + '@' + version]['checksum']), latest)

    def compatible():
        # --locked makes Cargo reject compatible transitive drift without rewriting the lock.
        run_bounded('cargo', 'update', '--locked', '--manifest-path', str(root / 'hosted/Cargo.toml'),
                    output_limit=1024 * 1024, timeout=180)
        return True
    compare('Hosted compatible dependency check', True, compatible)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--code-only', action='store_true',
                        help='check public releases and code pins without querying image registries')
    options = parser.parse_args(argv)
    check_openbao_packaging(ROOT)
    issues = []
    def compare(label, expected, read):
        try:
            actual = read()
            if actual != expected:
                issues.append(f'{label}: pinned {expected}; upstream {actual}; review required')
            else:
                print(f'{label}: current ({actual})')
        except Exception as error:
            issues.append(f'{label}: verification unavailable ({type(error).__name__})')
    rust = tomllib.loads((ROOT / 'rust-toolchain.toml').read_text())['toolchain']['channel']
    compare('GitHub workload identity metadata', True, github_identity_current)
    compare('Rust stable', rust, lambda: tomllib.loads(fetch('https://static.rust-lang.org/dist/channel-rust-stable.toml').decode())['pkg']['rust']['version'].split()[0])
    metadata = parse_json((ROOT / 'docs/upstream-lock.json').read_text())
    tags = local_bindings(ROOT, metadata)
    for name, (version, digest) in ci_tools((ROOT / 'scripts/ci-tools.lock').read_text()).items():
        def latest_crate(name=name):
            data = parse_json(fetch(f'https://crates.io/api/v1/crates/{name}'))
            latest = crate_version(data)
            return latest, crate_checksum(data, latest)
        compare(name + ' version and checksum', (version, digest), latest_crate)
    lock = (ROOT / 'scripts/python-tools.lock').read_text()
    python_pin = re.search(r'^PyYAML==([0-9.]+)', lock, re.MULTILINE)[1]
    def latest_python():
        data = parse_json(fetch('https://pypi.org/pypi/PyYAML/json'))
        return python_release(data), check_wheels(lock, data)
    compare('PyYAML workflow parser and wheel set', (python_pin, True), latest_python)
    compare('Optional reference parser', True, lambda: node_tool(ROOT, 'reference-driver', 'acorn'))
    compare('Optional browser test driver', True, lambda: browser_driver(ROOT))
    compare('Optional Unicorn emulator wheel', True, lambda: target_test_wheel(
        (ROOT / 'scripts/target-test.lock').read_text(),
        parse_json(fetch('https://pypi.org/pypi/unicorn/json'))))
    for repo, commit in metadata['github_commits'].items():
        compare(repo + ' tagged commit', commit, lambda repo=repo: tag_commit(fetch, repo, metadata['github_releases'][repo]))
    for repo, version in metadata['github_releases'].items():
        compare(repo, version, lambda repo=repo: release_tag(repo))
    hosted(compare)
    compare('PostgreSQL 19 release', metadata['postgres'], lambda: postgres_version(fetch('https://www.postgresql.org/ftp/source/').decode()))
    source = parse_json((ROOT / 'deploy/podman/postgres/source.lock.json').read_text())
    compare('PostgreSQL source checksum', source['sha256'], lambda: fetch(source['checksum_source']).decode().split()[0])
    references(tags, compare, code_only=options.code_only)
    for repo, version in metadata.get('optional_github_releases', {}).items():
        compare(repo + ' (optional, not admitted)', version, lambda repo=repo: release_tag(repo))
    workspace = parse_json(run_bounded('cargo', 'metadata', '--locked', '--offline', '--all-features', '--format-version', '1',
                                       '--manifest-path', str(ROOT / 'Cargo.toml'), output_limit=4 * 1024 * 1024).stdout)
    for package in workspace['packages']:
        if package['source'] is not None:
            compare(package['name'], package['version'], lambda name=package['name']: crate_version(parse_json(fetch(f'https://crates.io/api/v1/crates/{name}'))))
    if issues:
        raise SystemExit('\n'.join(issues))

if __name__ == '__main__':
    main()
