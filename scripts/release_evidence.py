"""Versioned release metadata from immutable Git objects on the trusted review host."""
import hashlib
import re
import tomllib
from release_source import source_tree_sha256
from process_limits import run_bounded
from sbom_privacy import parse_public_json, validate_inventory, MAX_PUBLIC_SBOM, MAX_PUBLIC_TOTAL_BYTES

VERSION = r'(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}(?:-rc\.(?:0|[1-9][0-9]{0,5}))?'
ID = r'[a-z0-9][a-z0-9-]{0,63}'
ARTIFACT = r'sbom/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.cdx\.json'
SEVERITIES = ('critical', 'high', 'medium', 'low')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args):
    return run_bounded('git', '--no-replace-objects', '-C', str(root), *args,
                       binary=True, timeout=30, output_limit=MAX_PUBLIC_SBOM).stdout


def blob(root, commit, path, limit):
    entry = git(root, 'ls-tree', '-z', commit, '--', path)
    require(entry.startswith(b'100644 blob ') and entry.endswith(b'\t' + path.encode() + b'\0'),
            'Missing regular evidence file: ' + path)
    oid = entry.split(b'\t')[0].split()[2].decode()
    size = int(git(root, 'cat-file', '-s', oid))
    require(0 < size <= limit, 'Evidence file outside size limit: ' + path)
    return git(root, 'cat-file', 'blob', oid)


def scope_at(root, candidate, version):
    path = f'docs/releases/v{version}-scope.toml'
    scope = tomllib.loads(blob(root, candidate, path, 16384).decode())
    require(set(scope) == {'schema', 'version', 'baseline', 'baseline_commit', 'assessor', 'reviewer', 'artifacts', 'targets'}
            and type(scope['schema']) is int and scope['schema'] == 1 and scope['version'] == version,
            'Invalid scope schema or version')
    require(isinstance(scope['baseline'], str) and re.fullmatch('v' + VERSION, scope['baseline'])
            and scope['baseline'] != 'v' + version, 'Invalid baseline')
    for key in ('assessor', 'reviewer'):
        require(isinstance(scope[key], str) and re.fullmatch(ID, scope[key]), 'Invalid scope identity')
    targets = scope['targets']
    require(isinstance(targets, dict) and 1 <= len(targets) <= 32 and
            all(re.fullmatch(ID, key) and description(value) for key, value in targets.items()),
            'Invalid target inventory')
    artifacts = scope['artifacts']
    require(isinstance(artifacts, list) and 1 <= len(artifacts) <= 32 and
            all(isinstance(p, str) and len(p) <= 200 and re.fullmatch(ARTIFACT, p) for p in artifacts)
            and len(artifacts) == len(set(artifacts)), 'Invalid artifact inventory')
    return scope


def description(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 512 and value.isprintable()


def bindings(root, candidate, scope):
    tree = source_tree_sha256(root, candidate)
    artifacts = {}
    remaining = MAX_PUBLIC_TOTAL_BYTES
    for path in scope['artifacts']:
        data = blob(root, candidate, path, min(remaining, MAX_PUBLIC_SBOM))
        remaining -= len(data)
        try:
            inventory = validate_inventory(parse_public_json(data))
            if path.startswith('sbom/images/'):
                service = path.removeprefix('sbom/images/').removesuffix('.cdx.json')
                name = inventory['metadata']['component']['name']
                require(isinstance(name, str) and name.startswith('runasmidja/' + service + '@')
                        and name.partition('@')[2].strip(), 'Inventory service mismatch')
        except (ValueError, KeyError, TypeError, RecursionError, RuntimeError):
            raise ValueError('Invalid committed inventory: ' + path) from None
        artifacts[path] = hashlib.sha256(data).hexdigest()
    return tree, artifacts


def validate_review(content, scope, candidate, tree, artifacts):
    # The only fenced block is the final structured review. Quoted examples
    # cannot supply header fields or satisfy a missing narrative section.
    parts = content.rstrip().split('\n```')
    require(len(parts) == 3 and parts[1].startswith('toml\n') and not parts[2],
            'Expected one final TOML review record')
    narrative, record, _ = parts
    # Restrict the source format. Never parse or rewrite HTML with a regex.
    # A literal less-than in prose can be written as &lt; in Markdown.
    require(not any(marker in narrative for marker in ('<', '-->', '--!>'))
            and not re.search(r'^[ \t]*(?:`{3,}|~{3,})', narrative, re.M),
            'Unexpected fence or hidden assessment text')
    sections = re.split(r'^## ([^\n]+)\n', narrative, flags=re.M)
    header = sections[0]
    headings = sections[1::2]
    require(all(not line or (index == 0 and line.startswith('# '))
                or re.fullmatch(r'(?:Status|Reviewed commit|Source SHA256|Unresolved (?:critical|high|medium|low)): .+', line)
                for index, line in enumerate(header.splitlines())), 'Unexpected assessment header')
    require(not re.search(r'^[ \t]*(?:Status|Reviewed commit|Source SHA256|Unresolved (?:critical|high|medium|low))[ \t]*:',
                          narrative[len(header):], re.M | re.I), 'Assessment fields belong in the header')
    require(set(headings).issubset({'Scope', 'Findings', 'Commands', 'Results', 'Remediation', 'Retest', 'Limitations'})
            and len(headings) == len(set(headings)), 'Unexpected or duplicate assessment heading')
    for heading in ('Findings', 'Commands', 'Results', 'Remediation', 'Retest', 'Limitations'):
        require(headings.count(heading) == 1 and sections[2 + 2 * headings.index(heading)].strip(),
                'Missing, empty or duplicate section: ' + heading)
    expected = {'Status': 'PASS', 'Reviewed commit': candidate, 'Source SHA256': tree}
    for key, value in expected.items():
        require(re.findall('^' + key + r':(.*)$', content, re.M) == [' ' + value] and
                re.findall('^' + key + r':(.*)$', header, re.M) == [' ' + value],
                'Missing, duplicate or stale ' + key)
    for level in SEVERITIES:
        counts = re.findall('^Unresolved ' + level + r':(.*)$', content, re.M)
        require(counts == re.findall('^Unresolved ' + level + r':(.*)$', header, re.M)
                and len(counts) == 1 and re.fullmatch(r' (?:0|[1-9][0-9]{0,3})', counts[0]),
                'Invalid unresolved ' + level + ' count')
        if level in ('critical', 'high'):
            require(counts == [' 0'], 'Unresolved ' + level + ' finding')
    review = tomllib.loads(record.removeprefix('toml\n'))
    require(set(review) == {'schema', 'assessor', 'reviewer', 'decision', 'disposition', 'targets', 'artifacts'}
            and type(review['schema']) is int and review['schema'] == 1, 'Invalid review schema')
    require(review['assessor'] == scope['assessor'] and review['reviewer'] == scope['reviewer']
            and review['decision'] == 'accept-scoped-source', 'Missing scoped maintainer review')
    require(description(review['disposition']), 'Missing finding disposition')
    targets = review['targets']
    require(isinstance(targets, dict) and targets.keys() == scope['targets'].keys()
            and all(description(v) and v.strip().startswith('PASS: ') and v.strip()[6:].strip()
                    for v in targets.values()), 'Missing passing target evidence')
    require(review['artifacts'] == artifacts, 'Missing or changed artifact evidence')


def candidate_scope(root, candidate, version):
    require(re.fullmatch(VERSION, version), 'Invalid release version')
    manifest = tomllib.loads(blob(root, candidate, 'Cargo.toml', 65536).decode())
    require(manifest['workspace']['package']['version'] == version, 'Workspace version mismatch')
    scope = scope_at(root, candidate, version)
    baseline = git(root, 'rev-parse', '--verify', f'refs/tags/{scope["baseline"]}^{{commit}}').strip()
    require(baseline.decode() == scope['baseline_commit'] and baseline.decode() != candidate and
            git(root, 'merge-base', candidate, baseline.decode()).strip() == baseline,
            'Candidate does not descend from scope baseline')
    return scope
