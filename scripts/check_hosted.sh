#!/usr/bin/env bash
# Host-only code checks. Fetch the locked graph once before invoking this offline gate.
set -euo pipefail
cd "$(dirname "$0")/.."
export CARGO_NET_OFFLINE=true
python3 scripts/hosted_cargo.py
manifest=hosted/Cargo.toml
cargo fmt --manifest-path "$manifest" --all -- --check
flags=(--manifest-path "$manifest" --workspace --locked --all-features)
cargo clippy "${flags[@]}" --all-targets -- -D warnings
cargo test "${flags[@]}"
cargo build "${flags[@]}" --bins --examples
if [[ "${1-}" != "--ci" ]]; then
    cargo test "${flags[@]}" --release
    RUSTDOCFLAGS="-D warnings" cargo doc "${flags[@]}" --no-deps
fi
