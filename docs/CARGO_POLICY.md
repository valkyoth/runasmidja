# Cargo feature and target admission

The maintainer accepted the v0.4.0 disposable foundation. The six first-party crates have no
external Rust dependencies. `cargo_policy.py` uses Cargo metadata, not dependency
counts or Rust comment matching. `docs/cargo-policy.json` explicitly admits each
package/version/source/path, feature map, full dependency declarations and build
script presence. Changes require a reviewed policy diff; no auto-admission occurs.

Profiles are no-alloc, alloc and std. Every declared edge, including build/dev,
optional and inactive target-specific dependencies, needs an admitted recipient
whose profile is no more permissive. Resolved nodes/features/edges are checked too.
First-party manifests must inherit workspace unsafe-forbid lints and disable
publishing. Cargo resolver 3 and the reviewed rust-toolchain pin are required.
Future host build tools need an explicit seam rather than an implicit exemption.

`portable_consumers.py` compiles each portable package independently and all
portable packages jointly on native Linux, thumbv7em-none-eabihf and Wasm with
no-default, default and all features. A no_std/no_main binary consumer with its
own panic handler and no allocator rejects std and alloc linkage. Alloc-profile
fixtures use no_std library consumers separately. The actual facade remains
no_std/no alloc; an alloc fixture is no claim of shipped alloc APIs.

Regressions compile real fixtures for native-only std leakage, comment-spoofed
no_std, alloc imports, feature unification, inherited lint enforcement and public
host-type leaks. Reviewed portable/provider and std-adapter fixtures pass.
The pinned compiler is used even when a temporary workspace has no toolchain file.

Run `scripts/checks.sh` for the common matrix. The policy admits at most 128
packages, 256 dependencies and 128 named features per package. Metadata and
consumer commands have 120-second timeouts. The 16 MiB metadata check is after
capture, not a streaming memory bound. These developer checks assume reviewed
source; they are not a sandbox for malicious Cargo/build-script execution.

This is not exhaustive feature-subset enumeration, a general public API AST
proof, a production browser execution test or a third-party provider audit.
Mutually exclusive future features need separately reviewed supported matrices.
Future public provider contracts require explicit type-level fixtures and review.
v0.10.1 verifies first-party Rust 2024, unique resolved package identities,
workspace lint inheritance, release overflow checks, panic abort, stripped
symbols and path trimming. The reviewed release profile has no per-package
overrides. The Cargo inventory gate matches the workspace, package versions,
dependency edges, local license expressions and producing tool against the
reviewed locks. Generation is offline and stages validated bytes before
replacing the public file.

The [fixture review](review-2027-01-01.md) and [scope checker](RELEASE_EVIDENCE.md)
cover separate concerns. Tests cannot attest a maintainer pentest.
