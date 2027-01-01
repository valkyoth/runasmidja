#!/usr/bin/env python3
"""Validate file limits, portable graph, documentation links and workflow pins."""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GENERATED = {Path(name) for name in ('.git', '.local', '.cargo-deny-advisory-dbs', 'target', 'hosted/target', 'fuzz/target')}
CODE = {'.rs', '.py', '.sh', '.yml', '.yaml', '.toml', '.js', '.mjs', '.cjs', '.ts', '.css', '.html'}


def sources(root):
    """Prune generated trees before descent. Checkout ancestors never affect policy."""
    def failed(error):
        raise error

    for folder, directories, files in os.walk(root, onerror=failed):
        base = Path(folder)
        relative = base.relative_to(root)
        directories[:] = [name for name in directories
                          if name != '__pycache__' and relative / name not in GENERATED]
        for name in files:
            path = base / name
            if path.suffix in CODE or path.suffix == '.md' or name in ('Containerfile', 'Dockerfile'):
                yield path


def check(root=ROOT):
    errors = []
    from workflow_policy import check as check_workflows
    errors.extend(check_workflows(root))
    from podman_policy import check as check_podman_policy
    errors.extend(check_podman_policy(root))
    from sbom_privacy import check_sboms
    errors.extend(check_sboms(root))
    for path in sources(root):
        if path.is_symlink() or not path.is_file():
            errors.append(f"{path}: expected a regular source or documentation file")
            continue
        content = path.read_text(encoding="utf-8")
        if path.suffix != '.md':
            if len(content.splitlines()) > 500:
                errors.append(f"{path}: exceeds 500 lines")
            continue
        for target in re.findall(r"\[[^\]]*\]\((<[^>\n]+>|[^\s)]+)\)", content):
            if target.startswith('<') and target.endswith('>'):
                target = target[1:-1]
            if target.startswith(("http:", "https:", "#", "mailto:")):
                continue
            if not (path.parent / target.split("#", 1)[0]).exists():
                errors.append(f"{path}: missing link {target}")
    return errors

if __name__ == "__main__":
    issues = check()
    if issues:
        raise SystemExit("\n".join(issues))
    from cargo_policy import check as check_cargo_policy
    check_cargo_policy(ROOT)
    from cargo_inventory import check as check_inventory
    check_inventory(ROOT)
    from hosted_cargo import check as check_hosted_inventory
    check_hosted_inventory(ROOT)
    print("Repository policy: PASS")
