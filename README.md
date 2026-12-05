<p align="center">
  <b>Runasmidja — Decode. Transform. Understand.</b><br>
  A security-first Rust data-transformation workbench with a portable no_std engine.
</p>

<div align="center">
  <a href="docs/IMPLEMENTATION_PLAN.md">Implementation Plan</a> |
  <a href="docs/RELEASE_PLAN.md">Release Plan</a> |
  <a href="docs/threat-model.md">Threat Model</a> |
  <a href="SECURITY.md">Security</a>
</div>

<br>

<p align="center">
  <img src=".github/images/runasmidja.webp" alt="Runasmidja — a Nordic workshop for decoding and transforming data">
</p>

# Runasmidja

Runasmidja is planned as a modern online CyberChef-style website and API.
The same Rust engine will execute in a browser worker and native hosts.
Browser processing is the default; saving, sharing, server execution and
external network operations are distinct explicit actions.

Signed release **v0.9.0** qualifies local build and release credential delivery.
The **v0.10.0 candidate** binds the maintainer's scoped review to the source,
target results and inventory hashes. To inspect the current candidate, run
`python3 scripts/check_release.py --describe 0.10.0`. See the
[review procedure](docs/RELEASE_EVIDENCE.md) and [assessment](security/pentest/v0.10.0.md).

GitHub checks code and dependencies; CodeQL uses Default setup. Container builds,
image scans and real service tests run locally before pushing. See the
[verification split](docs/RELEASE_RUNBOOK.md#local-pre-push-and-github-checks).

The [release plan](docs/RELEASE_PLAN.md) defines 386 small pre-1.0 passes,
through `0.386.0`, with further versions whenever needed. `1.0.0` is the first
serious production release with complete declared website/API functionality.
Desktop/mobile GUIs follow afterward.
The [gap reconciliation](docs/gap-reconciliation-2026-10-03.md) adds verified
prerequisite owners and stronger acceptance while preserving all 240 reference
workstreams. These are planned controls, not implemented remediation.

## Development

Rust **1.100.1**, edition 2024; EUPL-1.2. Weekly automation checks stable Rust,
crates, security tools, the pinned tooling-only PyYAML parser, GitHub Actions and
service upstream releases. Python checks use the private `.local/check-tools`
environment; no Rust/runtime dependency is added. See [workflow policy](docs/WORKFLOW_POLICY.md).

```sh
rustup target add --toolchain 1.100.1 thumbv7em-none-eabihf wasm32-unknown-unknown
scripts/install_python_tools.sh
scripts/checks.sh
cargo run -p runasmidja-server -- 18080
```

The development probe binds loopback and serves only `GET /healthz`.
It is disposable test infrastructure and will be replaced by a qualified HTTP
adapter. It is not the planned public API.

```sh
python3 scripts/install_image_tools.py
python3 scripts/stack.py up
python3 scripts/stack.py smoke
python3 scripts/stack.py stop
```

Dependencies run in rootless Podman: PostgreSQL **19.0**, OpenBao **2.7.3**
and Valkey **9.2.1**. PostgreSQL uses pinned official source on Wolfi; OpenBao
uses its verified upstream static binary on Wolfi; Valkey uses its official
Chainguard Wolfi image. Private custody lives on login-session tmpfs under `/run/user/<uid>/runasmidja-v090-services`;
older fixture data is retained separately, without migration.
OpenBao initializes over TLS with audit, KV v2, scoped AppRole and revoked root.
Signatures and exact-image scans precede startup. The maintainer-approved
[development risk policy](docs/DEVELOPMENT_IMAGE_POLICY.md) retains OpenBao's
bundled Go advisory as **accepted-risk-not-clean** for synthetic disposable tests.
OS-package, scanner and provenance failures still block. This is no production waiver.
See [local stack](docs/local-stack.md) and [PostgreSQL](deploy/podman/postgres/README.md)/
[OpenBao](deploy/podman/openbao/README.md) recipes.
The new fixture obtains database/cache passwords from OpenBao before dependent
startup, using separate scoped provisioning/runtime identities and version reuse.
Startup removes the temporary password and ACL delivery files after use. All project-operated secrets, including initialization/private
build/release credentials, must come through OpenBao; public Rust builds need
none. See [secret lifecycle](docs/SECRETS_POLICY.md) for bootstrap custody.

## Reproduce the build and release credential tests

Run this from the checkout on Linux with rootless Podman and rustup. Stop any
other Runasmidja fixture using its own instance first. The local stack needs
three free loopback ports and network access to verify public images and tools.
See the [host prerequisites](docs/local-stack.md).

```sh
(
  set -eu
  export RUNASMIDJA_STACK_ID=v090-identity
  python3 scripts/install_image_tools.py
  scripts/qualify_public_build.sh
  python3 scripts/stack.py up
  trap 'python3 scripts/stack.py stop' EXIT
  python3 scripts/qualify_build_identity.py
)
```

The first test installs the pinned Rust toolchain into a fresh directory and
runs the workspace tests offline without project credentials. The second test
uses real OpenBao and locally signed test identities. Success prints
`Real JWT signature/claims, four purpose policies, Transit signing, expiry, revocation and reacquisition: PASS`.
It also checks denials with a stopped or sealed vault and scans the fixture
for leaked credentials. The command exits unsuccessfully if a check fails.

This verifies local credential delivery. Before activating private GitHub
publishing or deployment, the intended job must also exchange a GitHub-issued
token with the destination vault. [Qualification scope](docs/releases/v0.9.0-scope.md)

## Workspace

| Crate | Boundary | Current behavior |
| --- | --- | --- |
| `runasmidja` | Public no_std facade | Re-exports portable boundaries |
| `runasmidja-core` | Allocation-free portable domain | Reserved foundation |
| `runasmidja-ports` | Application-owned integration contracts | Reserved foundation |
| `runasmidja-html` | HTML/formatting extraction to future Vef | Reserved foundation |
| `runasmidja-crypto` | Crypto/TLS extraction to future Brynja | Reserved foundation |
| `runasmidja-server` | Linux process/I/O adapter | Loopback health probe |

Portable crates are always `no_std`, forbid unsafe code and have no external
runtime dependencies. Hosted adapters may use reviewed dependencies. The
website and service SDKs are not claimed to be allocation-free or no_std.
Every code file has a hard 500-line ceiling.

## Product and evidence

[Implementation plan](docs/IMPLEMENTATION_PLAN.md),
[version plan](docs/VERSION_PLAN.md),
[architecture](docs/ARCHITECTURE.md),
[testing](docs/testing.md),
[release runbook](docs/RELEASE_RUNBOOK.md),
[security controls](docs/security-controls.md),
[dependency policy](docs/supply-chain-security.md),
[candidate release notes](release-notes/v0.10.0.md),
[tagged foundation notes](release-notes/v0.1.0.md).

The [original idea](docs/IDEA.md) and [supplied planning bundle](docs/reference/workbench-plan/README.md)
are retained as design inputs. Their historical compiler/provider statements
are not current implementation evidence.

Operation search will work locally over descriptors. Saved-recipe metadata
search has an early portable SearchService contract and two planned backends:
repository search and optional Meilisearch. Both will be implemented/tested with
hosted persistence; operators may enable or disable Meilisearch without changing
the UI/API or recipe schema. Payloads/secrets are excluded and current database
permissions govern results. See [search design](docs/SEARCH_DESIGN.md).

## License

European Union Public Licence **1.2**: [LICENSE](LICENSE).
