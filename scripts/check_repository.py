#!/usr/bin/env python3
"""Validate file limits, portable graph, documentation links and workflow pins."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def check(root=ROOT):
    errors = []
    from workflow_policy import check as check_workflows
    errors.extend(check_workflows(root))
    from podman_policy import check as check_podman_policy
    errors.extend(check_podman_policy(root))
    from sbom_privacy import check_sboms
    errors.extend(check_sboms(root))
    for base in (root,):
        for path in base.rglob("*"):
            if any(part in {"target", ".git", ".local", "__pycache__", ".cargo-deny-advisory-dbs"} for part in path.parts):
                continue
            if path.suffix not in {".rs", ".py", ".sh", ".yml", ".yaml", ".toml", ".js", ".ts", ".css", ".html"} and path.name not in {"Containerfile", "Dockerfile"}:
                continue
            content = path.read_text()
            if len(content.splitlines()) > 500:
                errors.append(f"{path}: exceeds 500 lines")
    for path in root.rglob("*.md"):
        if any(part in {"target", ".git", ".local", ".cargo-deny-advisory-dbs"} for part in path.parts):
            continue
        for target in re.findall(r"\[[^\]]*\]\((<[^>\n]+>|[^\s)]+)\)", path.read_text()):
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
    print("Repository policy: PASS")
