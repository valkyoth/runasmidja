#!/usr/bin/env bash
# Cold toolchain installation and offline compilation without project credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
version=$(python3 -c "import tomllib; print(tomllib.load(open('rust-toolchain.toml','rb'))['toolchain']['channel'])")
rustup_bin=$(command -v rustup)
mkdir -m 700 "$work/src" "$work/cargo" "$work/rustup"
cp Cargo.toml Cargo.lock README.md LICENSE "$work/src/"
cp -R crates "$work/src/"
cd "$work/src"
clean=(env -i "CARGO_HOME=$work/cargo" "RUSTUP_HOME=$work/rustup" "PATH=/usr/bin:/bin")
"${clean[@]}" "$rustup_bin" toolchain install "$version" --profile minimal --no-self-update
cargo_bin=$("${clean[@]}" "$rustup_bin" which --toolchain "$version" cargo)
env -i "CARGO_HOME=$work/cargo" "PATH=$(dirname "$cargo_bin"):/usr/bin:/bin" \
    "$cargo_bin" test --offline --locked --workspace --all-features
test ! -e "$work/cargo/credentials" && test ! -e "$work/cargo/credentials.toml"
