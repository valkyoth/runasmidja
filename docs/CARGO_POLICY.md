# Cargo feature and target admission

The local workspace has no external Rust dependencies. `cargo_policy.py` uses Cargo metadata, not dependency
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
own panic handler and no allocator rejects std and alloc linkage. The no-alloc packages keep a dedicated joint consumer even when an alloc package
is present. Separate no_std library consumers with an explicit panic handler
check each alloc package and the unified portable graph for std linkage.

| Graph | Native | Thumb Cortex-M4 | Wasm |
| --- | --- | --- | --- |
| Fixed core and kernel | Compile and execute | Compile and emulate | Compile and execute in Node |
| Facade and no-alloc peers | Compile and test | Compile | Compile and exercise the browser subset |
| [Recipe compiler](../crates/runasmidja-recipe/README.md) with alloc | Compile and execute | Compile library | Compile library |
| Standard hosts | Linux CLI, probe and tests | Unsupported | Dedicated Worker with Wasm browser adapter |

`scripts/check_no_std.sh` covers the feature matrix. Use the [target harness](releases/v0.13.0-scope.md)
to run `.local/target-tests/bin/python3 scripts/check_portable_vectors.py`.
Neither emulation nor a library check qualifies a deployed microcontroller.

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

## Optional hosted graph

From v0.17.0 the [host workspace](../hosted/Cargo.toml) has its own lock
and [policy](../hosted/deny.toml). The first adapter admits the exact
[SDK](https://docs.rs/openbao-sdk/2.3.1/openbao_sdk/) with `kv2`, `token` and
`rustls-tls` plus Tokio for its single-thread runtime. SDK HTTP, TLS and
secret-storage providers are confined to the adapter. No dependency edge
from the local workspace leads here. The hosted adapter imports the portable
ports crate by exact local path and version. Run the
[hosted checks](../hosted/runasmidja-openbao/README.md) for all changes
to its graph.

The [host inventory](../sbom/hosted.cdx.json) covers the entire lock,
including build dependencies and inactive targets. The pinned cargo-sbom
export skips some build edges. `scripts/hosted_cargo.py` instead derives
a deterministic CycloneDX 1.5 document from locked Cargo metadata and
checks every edge against Cargo.lock. It includes archive SHA-256,
license expressions, resolved features, build scripts and proc macros.
The common gate checks locked identities offline. The separate host gate
recomputes the full 256-package maximum graph after fetching the locked
sources. After an intentional review, use `python3 scripts/hosted_cargo.py
--write` and review the diff. Regeneration is never part of admission.

Native TLS dependencies include AWS-LC and its C/assembly build chain.
Other external code such as the Tokio runtime and sanitization backend
uses low-level operations. This is upstream trusted code. The adapter
forbids first-party unsafe code. Check transitive updates, feature
unification, licenses, build scripts, native toolchain and advisories
before accepting an update. One exact CA dataset has a license exception.
The private adapter does not use public roots. Duplicate-version exclusions
cover specific Windows ABIs and one procedural macro dependency used by
JNI. No blanket duplicate or advisory exclusions. The full graph spans
other targets but only the Linux host adapter is tested. Redistributed
artifacts will require notices and runtime-specific inventory.

The [fixture review](review-2027-01-01.md) and [scope checker](RELEASE_EVIDENCE.md)
cover separate concerns. Tests cannot attest a maintainer pentest.
