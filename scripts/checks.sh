#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -x .local/check-tools/bin/python3 ]]; then
    export PATH="$PWD/.local/check-tools/bin:$PATH"
fi
python3 scripts/check_repository.py
python3 scripts/public_build_policy.py
cargo fmt --all -- --check
python3 scripts/build_catalogue.py --check
cargo clippy --locked --workspace --all-targets --all-features -- -D warnings
cargo test --locked --workspace
cargo test --locked --workspace --release
cargo test --locked --workspace --all-features
cargo doc --locked --workspace --no-deps
scripts/check_no_std.sh
python3 -m unittest discover -s scripts -p 'test_*.py'
