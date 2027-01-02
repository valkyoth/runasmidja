<p align="center">
  <b>Runasmidja — Decode. Transform. Understand.</b><br>
  A local-first data transformation workbench in development with a portable Rust core.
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

Decode hexadecimal data locally in a browser or from the command line.
Both use the same Rust engine. Try the editable example to see a UTF-8
preview and the exact output bytes. No account or Podman setup is needed.

The CLI and browser client can run [linear recipes](docs/api/linear.md)
with up to 16 steps. The [shared work limit](docs/api/linear.md#work-admission)
can reduce the maximum input size for longer recipes. The page currently exposes the decoder.
Use synthetic input on a trusted machine. The [Web API plan](docs/WEB_API.md) gives the
hosted website and independent clients the same documented endpoints.
The local client works without an API connection. Hosted decoding,
saving, recipe editing and sharing are future work.

The latest signed release is [v0.10.0](release-notes/v0.10.0.md).
The [v0.25.0 development checkpoint](release-notes/v0.25.0.md) is untagged.
Each checkpoint has its own tests and commit. Maintainer assessment is
deferred. Run `python3 scripts/check_release.py --describe 0.25.0` on the
clean checkpoint for its exact source and inventory hashes.

GitHub checks code and dependencies with CodeQL Default setup. Container builds,
image scans and real service tests run locally before pushing. See the
[verification split](docs/RELEASE_RUNBOOK.md#local-pre-push-and-github-checks).

## Where the project is going

- **Learn by example.** The first browser example is available now. The v0.41.0
  alpha should let a visitor run, edit and repair a short recipe. Later
  [guided recipes](docs/GUIDED_RECIPES.md) add reproducible test cases, step
  comparisons and optional local AI suggestions. Reviewing a suggestion,
  applying it and running it are separate actions. No model is required.
- **Plan for long-lived data.** The [post-quantum migration plan](docs/POST_QUANTUM.md)
  covers connections, identities, backups and signed releases. The current
  foundation has no qualified post-quantum protection.
- **Ship in small steps.** The [roadmap](docs/RELEASE_PLAN.md) covers 400
  minor passes through `0.400.0`, preserving all 240 original workstreams.
  The [reference inventory](docs/reference/catalogue/README.md) tracks
  operation, argument, recipe, workbench and target gaps independently.
  v1.0.0 is the first production website/API release. Desktop and mobile
  clients follow later.

## Local quick start

From a trusted checkout on Linux with rustup and Python 3, start the
browser demo. The first two commands install build tools once.

```sh
rustup target add wasm32-unknown-unknown
rustup component add llvm-tools
python3 scripts/serve_local.py
```

Open the printed loopback address in Chrome or Chromium and choose
**Run**. `48656c6c6f` becomes `Hello`. Remove the last digit and try
again to see where the pair broke. **Use example** restores the input.
Open **Help** and search for `base16` or `encoder` to inspect
[installed operations](docs/OPERATIONS.md) without changing the input.
The encoder options are a preview. **Run** still decodes hex.
Stop the server with Ctrl+C. [Browser test instructions](docs/releases/v0.14.0-scope.md#reproduce-w14)

The native decoder needs only the Rust toolchain. It reads strict
hexadecimal input from stdin and writes raw bytes to stdout.

```sh
printf %s 48656c6c6f | cargo run --quiet --locked -p runasmidja-cli
```

To run a recipe, pass public operation names and versions after `--recipe`.
This example decodes a greeting, checks its UTF-8 and produces `Hello`.

```sh
printf %s 48656c6c6f | cargo run --quiet --locked --offline -p runasmidja-cli -- \
  --recipe hex.decode@1 text.decode@1
```

To search the same local catalogue, pass `--find` and supply the term
on stdin. A match prints the operation ID and revision. No match leaves
stdout empty.

```sh
printf %s base16 | cargo run --quiet --locked --offline -p runasmidja-cli -- --find
```

For the separate development health probe, run `cargo run --locked -p runasmidja-server -- 18080`.
From another terminal try `curl --fail http://127.0.0.1:18080/healthz`.
This private development listener responds with `ok`. Stop it with Ctrl+C.
It needs no containers, account, database, vault or scanner.

## Build a client

See the [application contract](docs/api/README.md) and
[JSON examples](docs/api/examples-v1.json). The browser and native tool
use the same Rust client. Run `python3 scripts/check_client.py` to test
an independent consumer. The Web API is planned. The health endpoint
does not run transformations.

## Contributor checks

Rust **1.101.0**, edition 2024, EUPL-1.2. Weekly automation checks stable Rust,
crates, security tools, the pinned tooling-only PyYAML parser, GitHub Actions and
service upstream releases. Python checks use the private `.local/check-tools`
environment. The local workspace uses only first-party dependencies.
The [hosted adapter](hosted/runasmidja-openbao/README.md) has its own Cargo
lock and tests. See [workflow policy](docs/WORKFLOW_POLICY.md).

`python3 scripts/check_freshness.py --code-only` compares public release
metadata without a container toolchain. The full weekly check also queries
registry digests. The weekly workflow runs `cargo audit` on both the root
and hosted lockfiles. Dependabot checks both workspaces for updates.
These checks are optional for ordinary use.

```sh
rustup target add --toolchain 1.101.0 thumbv7em-none-eabihf wasm32-unknown-unknown
scripts/install_python_tools.sh
scripts/checks.sh
```

## Optional service tests

The [OpenBao SDK exercise](hosted/runasmidja-openbao/README.md) checks
a real TLS connection, exact server compatibility and grant revocation.
The [reference exercise](docs/SECRET_REFERENCES.md) tests scope, version,
delivery and expiry for disposable service and build credentials.
The [rotation exercise](docs/SECRET_ROTATION.md) covers a separate
synthetic credential across renewal, a version switch and restart.
Build the optional host code separately with `cargo fetch --locked
--manifest-path hosted/Cargo.toml` followed by `scripts/check_hosted.sh`.

To exercise only the health probe behind [Fluxheim](deploy/podman/fluxheim/README.md)
run `python3 scripts/qualify_fluxheim.py` on Linux with rootless Podman.
This isolated smoke test uses no project secrets and publishes no ports.
[Deployment choices](docs/CONTAINER_DEPLOYMENT_PLAN.md) separate local use,
an operator's own services and the strict reference fixtures.

To run the **maintainer stack** below, use Linux with rootless Podman,
the [documented prerequisites](docs/local-stack.md) and TLS key logging
disabled. Vault access refuses a set `SSLKEYLOGFILE`.

```sh
python3 scripts/install_image_tools.py
python3 scripts/stack.py up
python3 scripts/stack.py smoke
python3 scripts/stack.py stop
```

The rootless fixture uses PostgreSQL **19.0** built from official source,
the verified OpenBao **2.7.4** static binary and Chainguard Valkey **9.2.2**
on Wolfi. Private custody lives on login-session tmpfs under
`/run/user/<uid>/runasmidja-v0101-services`. Older fixture data stays separate.
OpenBao initializes over TLS with audit, KV v2, scoped AppRole and revoked root.
Signatures and exact-image scans precede startup. The maintainer-approved
[development risk policy](docs/DEVELOPMENT_IMAGE_POLICY.md) retains OpenBao's
bundled Go advisory as **accepted-risk-not-clean** for synthetic disposable tests.
OS-package, scanner and provenance failures still block. This is no production waiver.
See [local stack](docs/local-stack.md) and [PostgreSQL](deploy/podman/postgres/README.md)/
[OpenBao](deploy/podman/openbao/README.md) recipes.
The fixture obtains database and cache passwords from OpenBao on every
startup and unlinks temporary delivery files after use. Project-operated
secrets, including private build and release credentials, must come through
OpenBao. Public Rust builds need none. See [secret lifecycle](docs/SECRETS_POLICY.md)
for bootstrap custody and recovery limits.

## Reproduce the build and release credential tests

Run this from the checkout on Linux with rootless Podman and rustup. Stop any
other Runasmidja fixture using its own instance first. The local stack needs
three free loopback ports and network access to verify public images and tools.
See the [host prerequisites](docs/local-stack.md).

```sh
(
  set -eu
  export RUNASMIDJA_STACK_ID=v0101-qualified
  python3 scripts/install_image_tools.py
  scripts/qualify_public_build.sh
  trap 'python3 scripts/stack.py stop' EXIT
  python3 scripts/stack_qualification.py
  python3 scripts/qualification_drift.py
  python3 scripts/qualify_build_identity.py
)
```

The first test installs the pinned Rust toolchain into a fresh directory and
runs the workspace tests offline without project credentials. The service
checks use disposable synthetic data, exercise restart and fault handling,
and check that a changed CPU quota prevents an unsafe stop. The last test
uses real OpenBao and locally signed test identities. Success prints
`Real JWT signature/claims, four purpose policies, Transit signing, expiry, revocation and reacquisition: PASS`.
It also checks denials with a stopped or sealed vault and scans the fixture
for leaked credentials. The command exits unsuccessfully if a check fails.

If the login session ends or the test SecretIDs expire, keep old custody
intact. With ports free, replace the `export` line above with these lines
to generate and display a new public instance ID. Keep the same ID for all
commands in that exercise. Never reuse an earlier name after losing its
session files.

```sh
suffix=$(python3 -c 'import secrets; print(secrets.token_hex(6))')
export RUNASMIDJA_STACK_ID="v0101-qualified-$suffix"
printf 'Test instance %s\n' "$RUNASMIDJA_STACK_ID"
```

This verifies local credential delivery. Before activating private GitHub
publishing or deployment, the intended job must also exchange a GitHub-issued
token with the destination vault. [Qualification scope](docs/releases/v0.9.0-scope.md)

## Workspace

| Crate | Boundary | Current behavior |
| --- | --- | --- |
| `runasmidja` | Public no_std facade | Re-exports portable boundaries |
| `runasmidja-core` | Allocation-free portable domain | Checked identities, budgets and stream progress |
| `runasmidja-api-model` | Versioned portable messages | Recipes, references and structured problems |
| `runasmidja-application` | Shared commands | Validation, explanation, approved runs, local lookup and metadata projection |
| `runasmidja-kernel` | Allocation-free byte processing | Incremental hexadecimal windows with explicit progress |
| `runasmidja-operation` | Reviewed catalogue | Port types, options, limits, examples and argument validation |
| `runasmidja-recipe` | Separate no_std + alloc compiler | Validates typed drafts without executing them |
| `runasmidja-linear` | Separate no_std + alloc runner | Approved local execution with private staging |
| `runasmidja-engine` | Execution and publication | One atomic operation |
| `runasmidja-browser` | Browser adapter | Dedicated Worker, Wasm and [bounded progress](docs/api/worker.md) |
| `runasmidja-cli` | Native adapter | Stdin and stdout |
| `runasmidja-ports` | Application-owned integration contracts | Single-use secret delivery and bounded metadata search |
| `runasmidja-search-host` | Std-only operator settings | Repository and optional ranked search contract fixtures |
| `runasmidja-html` | HTML/formatting extraction to future Vef | Reserved foundation |
| `runasmidja-crypto` | Crypto/TLS extraction to future Brynja | Reserved foundation |
| `runasmidja-server` | Linux process/I/O adapter | Loopback health probe |
| `runasmidja-openbao` | Separate hosted workspace | Private TLS and versioned KV reads |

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
[candidate release notes](release-notes/v0.10.1.md),
[tagged foundation notes](release-notes/v0.1.0.md).

The [original idea](docs/IDEA.md) and [supplied planning bundle](docs/reference/workbench-plan/README.md)
are retained as design inputs. Their historical compiler/provider statements
are not current implementation evidence.

Operation search uses installed descriptors locally. For saved recipes,
the [portable search contract](docs/api/README.md#search) checks access
and publication before returning metadata. Tests exercise both repository
and optional Meilisearch profiles. Real providers and hosted storage
are [planned](docs/SEARCH_DESIGN.md#hosted-delivery-sequence).

## License

[European Union Public Licence 1.2](LICENSE).
