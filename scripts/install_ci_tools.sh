#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if (( $# > 1 )) || { (( $# == 1 )) && [[ "$1" != --audit-only ]]; }; then
    echo "Expected no arguments or --audit-only" >&2
    exit 2
fi
audit_only=$#
installed=0
task_dir=$(mktemp -d)
trap 'rm -rf "$task_dir"' EXIT
while read -r tool version digest; do
    if (( audit_only )) && [[ "$tool" != cargo-audit ]]; then
        continue
    fi
    curl --fail --silent --show-error --location --max-time 120 --max-filesize 16777216 "https://crates.io/api/v1/crates/$tool/$version/download" -o "$task_dir/$tool.crate"
    printf '%s  %s\n' "$digest" "$task_dir/$tool.crate" | sha256sum --check
    source_dir="$task_dir/$tool-$version"
    python3 scripts/tool_archive.py "$task_dir/$tool.crate" "$source_dir" "$tool" "$version"
    cargo fetch --locked --manifest-path "$source_dir/Cargo.toml"
    cargo install --locked --offline --path "$source_dir"
    installed=$((installed + 1))
done < scripts/ci-tools.lock
if (( installed == 0 || (audit_only && installed != 1) )); then
    echo "Missing or ambiguous CI tool selection" >&2
    exit 1
fi
