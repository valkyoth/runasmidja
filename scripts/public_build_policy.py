"""Public hosted checks have no project credential or workload identity grants."""
import json
import re
import subprocess
import tomllib
from pathlib import Path
from workflow_yaml import load


def has_secret(value):
    if isinstance(value, dict):
        return any(has_secret(k) or has_secret(v) for k, v in value.items())
    if isinstance(value, list):
        return any(has_secret(v) for v in value)
    return isinstance(value, str) and re.search(r'\bsecrets\b', value, re.I) is not None


def public_workflow(data):
    if any(key != key.lower() for key in data):
        raise ValueError('Noncanonical public workflow key')
    events = data.get('on')
    if not isinstance(events, dict) or not events or set(events) - {
            'push', 'pull_request', 'workflow_dispatch', 'schedule'}:
        raise ValueError('Unexpected public workflow trigger')
    if data.get('permissions') != {'contents': 'read'} or has_secret(data):
        raise ValueError('Public workflow credentials or permission drift')
    for job in data['jobs'].values():
        if (any(key != key.lower() for key in job) or {'environment', 'permissions', 'uses'} & job.keys()
                or job.get('runs-on') != 'ubuntu-latest'):
            raise ValueError('Unexpected public job authority or runner')


def public_actions(data, checkout):
    """Only the monitored checkout may execute under the current public profile."""
    jobs = data['jobs']
    if len(jobs) != 1 or not re.fullmatch('[a-f0-9]{40}', checkout):
        raise ValueError('Unexpected workflow topology or checkout commit')
    job = next(iter(jobs.values()))
    steps = job.get('steps', [])
    if 'container' in job or 'services' in job or len(steps) < 3:
        raise ValueError('Public bootstrap must run directly on the reviewed runner')
    first = steps[0]
    inputs = first.get('with', {})
    if (set(first) != {'uses', 'with'} or first['uses'] != 'actions/checkout@' + checkout
            or set(inputs) - {'persist-credentials', 'fetch-depth'} or inputs.get('persist-credentials') != 'false'
            or inputs.get('fetch-depth', '1') not in ('0', '1', '2')
            or steps[1] != {'run': 'scripts/install_python_tools.sh'}
            or steps[2] != {'run': '.local/check-tools/bin/python3 scripts/workflow_policy.py'}
            or any(any(key.lower() == 'uses' for key in step) for step in steps[1:])):
        raise ValueError('Public workflow action or bootstrap drift')


def cargo_file(path):
    if path.name in ('credentials', 'credentials.toml'):
        raise ValueError('Cargo credential file in source')
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError('Unsafe Cargo configuration source')
    data = tomllib.loads(path.read_text())
    for table in [data.get('registry', {}), *data.get('registries', {}).values()]:
        if 'token' in table or 'secret-key' in table:
            raise ValueError('Cargo registry credential in source')
    for key in data.get('env', {}):
        if key.startswith('CARGO_REGISTR') and key.endswith(('TOKEN', 'SECRET_KEY')):
            raise ValueError('Cargo credential environment in source')


def check(root):
    checkout = json.loads((root / 'docs/upstream-lock.json').read_bytes())['github_commits']['actions/checkout']
    for path in (root / '.github/workflows').iterdir():
        if path.suffix in ('.yaml', '.yml'):
            data = load(path)
            public_workflow(data)
            public_actions(data, checkout)
    # Includes staged files; no credential content is written to diagnostics.
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).split(b'\0')
    for name in filter(None, names):
        path = Path(name.decode())
        if path.parent.name == '.cargo' and path.name in ('credentials', 'credentials.toml', 'config', 'config.toml'):
            cargo_file(root / path)


if __name__ == '__main__':
    check(Path(__file__).resolve().parent.parent)
    print('Public workflow grants and Cargo credential inventory: PASS')
