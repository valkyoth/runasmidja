"""Public hosted checks have no project credential or workload identity grants."""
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
    for path in (root / '.github/workflows').iterdir():
        if path.suffix in ('.yaml', '.yml'):
            public_workflow(load(path))
    # Includes staged files; no credential content is written to diagnostics.
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).split(b'\0')
    for name in filter(None, names):
        path = Path(name.decode())
        if path.parent.name == '.cargo' and path.name in ('credentials', 'credentials.toml', 'config', 'config.toml'):
            cargo_file(root / path)


if __name__ == '__main__':
    check(Path(__file__).resolve().parent.parent)
    print('Public workflow grants and Cargo credential inventory: PASS')
