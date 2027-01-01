#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
cargo deny --manifest-path hosted/Cargo.toml --config hosted/deny.toml --locked check
cargo audit --file hosted/Cargo.lock --deny warnings
