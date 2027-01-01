"""Cross-check release announcements against the actual artifacts in use."""
from strict_json import parse_json
import re
import tomllib

SHA256 = r'[0-9a-f]{64}'


def tag_commit(fetch, repository, version):
    """Peel a direct or annotated GitHub release tag at a fixed public endpoint."""
    if not re.fullmatch(r'[A-Za-z0-9_-]+/[A-Za-z0-9_-]+', repository) or not re.fullmatch(r'v?\d+\.\d+\.\d+', version):
        raise ValueError('Unexpected release identity')
    base = f'https://api.github.com/repos/{repository}/git/'
    data = parse_json(fetch(base + 'ref/tags/' + version))
    if data['ref'] != 'refs/tags/' + version:
        raise ValueError('Unexpected GitHub ref')
    obj = data['object']
    if obj['type'] == 'tag' and re.fullmatch(r'[a-f0-9]{40}', obj['sha']):
        tag = parse_json(fetch(base + 'tags/' + obj['sha']))
        if tag['tag'] != version or tag['sha'] != obj['sha']:
            raise ValueError('Mismatched annotated release tag')
        obj = tag['object']
    if obj['type'] != 'commit' or not re.fullmatch(r'[a-f0-9]{40}', obj['sha']):
        raise ValueError('Expected Git commit')
    return obj['sha']


def crate_checksum(data, version):
    matches = [item['checksum'] for item in data['versions']
               if item['num'] == version and item.get('yanked') is False]
    if len(matches) != 1 or not re.fullmatch(SHA256, matches[0]):
        raise ValueError('Missing or ambiguous crate release checksum')
    return matches[0]


def check_wheels(lock, data):
    version = data['info']['version']
    digests = sorted(file['digests']['sha256'] for file in data['urls']
                     if file['packagetype'] == 'bdist_wheel' and file['yanked'] is False)
    if (not digests or len(digests) != len(set(digests))
            or not all(re.fullmatch(SHA256, value) for value in digests)):
        raise ValueError('Invalid wheel inventory')
    lines = [line.strip() for line in lock.splitlines() if not line.startswith('#')]
    expected = [f'PyYAML=={version}', *['--hash=sha256:' + h for h in digests]]
    return lines == [line + ' \\' for line in expected[:-1]] + expected[-1:]


def ci_tools(lock):
    """No removed, duplicated, redirected or partially consumed tool lines."""
    tools = {}
    if not lock.endswith('\n'):
        raise ValueError('Incomplete tool lock')
    for line in lock.splitlines():
        if not re.fullmatch(r'cargo-(deny|audit|sbom) [0-9]+\.[0-9]+\.[0-9]+ ' + SHA256, line):
            raise ValueError('Invalid tool lock')
        name, version, digest = line.split()
        if name in tools:
            raise ValueError('Duplicate tool lock')
        tools[name] = (version, digest)
    if set(tools) != {'cargo-deny', 'cargo-audit', 'cargo-sbom'}:
        raise ValueError('Missing required tool')
    return tools


def parser_binding(root, package_version):
    """Check all three pins without depending on the ambient Python packages."""
    lock = (root / 'scripts/python-tools.lock').read_text()
    pins = re.findall(r'^PyYAML==([0-9]+\.[0-9]+\.[0-9]+) \\$', lock, re.M)
    declared = re.findall(r"^VERSION = '([0-9.]+)'$", (root / 'scripts/workflow_yaml.py').read_text(), re.M)
    if len(pins) != 1 or pins != declared:
        raise ValueError('Parser installation and runtime pins differ')
    version = pins[0]
    sbom = parse_json((root / 'sbom/workflow-tooling.cdx.json').read_bytes())
    components = sbom['components']
    if (sbom['metadata']['component']['version'] != package_version or len(components) != 1
            or components[0]['name'] != 'PyYAML' or components[0]['version'] != version
            or components[0]['purl'] != 'pkg:pypi/pyyaml@' + version):
        raise ValueError('Parser inventory drift')
    return version


def local_bindings(root, metadata):
    """A monitored version must not drift away from a local recipe or installer."""
    def read(name):
        return parse_json((root / name).read_bytes())
    workspace = tomllib.loads((root / 'Cargo.toml').read_text())['workspace']['package']
    rust = tomllib.loads((root / 'rust-toolchain.toml').read_text())['toolchain']['channel']
    if rust != workspace['rust-version']:
        raise ValueError('Workspace and Rust toolchain pins differ')
    versions = metadata['github_releases']
    if (set(versions) != {'actions/checkout', 'actions/upload-artifact', 'gchq/CyberChef',
                           'aquasecurity/trivy', 'sigstore/cosign', 'openbao/openbao', 'valkey-io/valkey'}
            or metadata.get('openbao_sdk_crate') != 'openbao-sdk'
            or set(metadata.get('optional_github_releases', {})) != {'meilisearch/meilisearch'}):
        raise ValueError('Monitored release inventory drift')
    parser_binding(root, workspace['version'])
    tools = read('scripts/image-tools.lock.json')
    for tool, repo in [('trivy', 'aquasecurity/trivy'), ('cosign', 'sigstore/cosign')]:
        pin = tools[tool]
        if (versions[repo] != 'v' + pin['version'] or not pin['url'].startswith(
                f'https://github.com/{repo}/releases/download/{versions[repo]}/')):
            raise ValueError('Installed tool differs from monitored publisher/version')
    if set(metadata['github_commits']) != {'actions/checkout', 'actions/upload-artifact', 'gchq/CyberChef'}:
        raise ValueError('Monitored commit inventory drift')
    frozen = read('deploy/podman/images.json')
    policy = read('deploy/podman/image-policy.json')
    if frozen != {name: policy[name]['image'] for name in ('postgres', 'openbao', 'valkey')}:
        raise ValueError('Fixture image references drifted from admission policy')
    source = read('deploy/podman/postgres/source.lock.json')
    url = f'https://ftp.postgresql.org/pub/source/v{metadata["postgres"]}/postgresql-{metadata["postgres"]}.tar.bz2'
    if (source['version'] != metadata['postgres'] or source['base'] != policy['wolfi-base']['image']
            or source['url'] != url or source['checksum_source'] != url + '.sha256'):
        raise ValueError('PostgreSQL source recipe drift')
    tags = read('deploy/podman/image-tags.json')
    policy['probe-base'] = read('deploy/podman/probe/image.lock.json')['probe-base']
    if set(tags) != {'openbao', 'valkey', 'wolfi-base', 'probe-base'}:
        raise ValueError('Discovery inventory drift')
    for name, tag in tags.items():
        repository = policy[name]['index'].split('@')[0]
        suffix = versions['openbao/openbao'].removeprefix('v') if name == 'openbao' else 'latest'
        if tag != repository + ':' + suffix:
            raise ValueError('Image tag differs from monitored repository or version')
    return {name: (tag, policy[name]['index'].split('@')[1]) for name, tag in tags.items()}
