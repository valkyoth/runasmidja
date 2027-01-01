# Automated Local Stack

Linux/rootless Podman, Python 3.11+, OpenSSL/Skopeo CLIs and free loopback ports
15432/18200/16379 are required. Python orchestrates tests; product code is Rust.
The public PostgreSQL build additionally requires systemd 254+ user delegation
and cgroup v2 CPU/memory/PID controllers; unsupported containment fails closed.
Podman must support `build --inherit-labels=false --inherit-annotations=false`.
Container builds, image scans and real service/fault qualification run locally
before pushing, not in GitHub CI. Keep private evidence in `.local`; copy only
reviewed public SBOMs into `sbom/images` and record results in the assessment.
Strict `python3 scripts/image_gate.py` intentionally rejects accepted-risk OpenBao.
`stack.py` enables the reviewed development policy for explicitly selected development admission.
See the [pre-push split](RELEASE_RUNBOOK.md#local-pre-push-and-github-checks).
Unsupported local build capabilities fail closed; OS/Podman updates remain
under the maintainer's normal Tumbleweed update policy.

```sh
python3 scripts/install_image_tools.py
python3 scripts/stack.py up
python3 scripts/stack.py smoke
python3 scripts/stack.py status
python3 scripts/stack.py stop
python3 scripts/stack_qualification.py
python3 scripts/qualification_drift.py
python3 scripts/stack.py stop
python3 scripts/qualification_bounds.py
python3 scripts/build_sandbox.py --qualify
```

PostgreSQL 19.0 now builds automatically from pinned official source on a
verified Wolfi base; no manual database installation is needed. The current
PostgreSQL/Valkey runtime inventories have no blocking findings. OpenBao retains
an affected bundled-Go HIGH advisory under the explicit development-only policy;
see [accepted risk](DEVELOPMENT_IMAGE_POLICY.md). Historical inventories and
[advisory evidence](../security/advisories/README.md) remain available. The original
official PostgreSQL image remains rejected (42 findings), not waived. See the
[remediation report](../security/pentest/v0.2.0.md) and
[image inventories](../sbom/images/README.md).
Cosign and Trivy are installed under ignored `.local/tools`, verified against
reviewed artifact hashes; Trivy also requires its publisher Sigstore bundle.
Cosign refreshes its normal user trust cache. No OS package upgrade is required.

OpenBao requires the exact signed release index, GitHub workflow identity/OIDC
issuer and Linux/amd64 leaf. The Wolfi base also requires its exact signed index,
reviewed Chainguard workflow/issuer and platform leaf. The source-build receipt
binds the reviewed recipe, source checksum, immutable local image ID and archive
config/layers; it is trusted-host custody, not a portable signed release.
APK uses the base's bundled repository signing keys. See the
[recipe and supported profile](../deploy/podman/postgres/README.md).
The maintainer accepted provenance exceptions for the original exact unsigned
PostgreSQL/Valkey digests; only the explicit official Valkey rollback profile
still uses its exception. The default Wolfi Valkey requires a signed index. They
do not waive CVEs and must be reviewed again on digest changes. Startup always
scans, with unfixed findings included and no ignore/VEX filter. Completed scans retain local per-image SBOMs even when findings block admission.
An operational scanner failure cannot produce fresh valid evidence.

The v0.10.1 service fixture uses the private login-session tmpfs at
`/run/user/<uid>/runasmidja-v0101-services` and `runasmidja-v0101-services-*` containers,
network and PostgreSQL volume. `RUNASMIDJA_STACK_ID` accepts a bounded lowercase
identifier for a separate test profile; ports stay fixed, so run only one profile
at a time. Every mutation verifies project/service/instance ownership labels.
Stop preflights all resources before stopping anything. Reused containers must
match the digest-pinned image's actual local image ID. The fixture compares launch settings, mounts, published ports, network
membership, privilege settings and limits, and uses captured container IDs.
The host account, engine and administrators remain trusted.

Only `v0101-qualified` and dedicated names matching
`v0101-qualified-` followed by 12 lowercase hexadecimal characters enable the
synthetic issuer and Cargo credential test. The suffix is a public instance
identifier. Use a fresh name after losing session custody or after expiry.
No normal service profile needs synthetic signing keys. The [README](../README.md#reproduce-the-build-and-release-credential-tests)
includes the local commands.

The legacy `.local/stack` and `runasmidja-test-*` fixture is untouched by these
commands. It must be stopped explicitly before the new profile can use its ports.
Do not remove its database volume or recovery material. New-profile tests do not
migrate old data or turn previously locally generated passwords into vault-issued
credentials. v0.8 added temporary delivery for new fixtures. Migration from legacy custody requires a separate drill.
There is no data reset/remove command. Never discard custody to bypass an error.

The current `upgrade-bounds` entrypoint can recreate verified containers.
It preflights the full fixture, stops services and removes only captured IDs
that still match and are stopped. It retains volumes and private custody.
Historical bounds migrations use the corresponding release checkout. Earlier `v02-reviewed`, `v02`, `v02-wolfi-ready` and development `v02-wolfi` profiles are stopped,
preserving all data/custody. The latter contains an incomplete experimental
initialization; it is not silently resumed or reset. The qualified fresh default
is independent of these profiles, not a migration. PostgreSQL cannot reuse the
original image's `/19/docker` layout without a separately tested migration.

`python3 scripts/build_postgres_image.py` explicitly rebuilds using current signed
APK packages. Missing build custody triggers this automatically; changed recipe,
base, archive or image identity fails closed. Rebuilds do not replace running
containers or migrate data automatically. Use a separate stopped-port profile
to qualify a changed image. The public build has a 30 MB source-download bound,
512 MiB streamed archive bound, 1 MiB output budget and 1,800-second deadline.
Compilation uses a private 3 GiB tmpfs-backed rootless store, a 2-CPU/5 GiB/no-swap/
512-task cgroup, and 2 GiB/no-extra-swap build steps. Its context whitelist
excludes vault state and all credentials. Archive byte limits apply before
writes; validated/scanned archives are imported only after containment completes.
See the [build contract](../deploy/podman/postgres/README.md).

## OpenBao first

Start with `SSLKEYLOGFILE` unset. The client refuses TLS key logging before
constructing any vault connection. It uses TLS 1.3, verifies the server name
against a certificate SAN and loads only the private trust anchor. OpenBao
starts before other services. The fixture generates its startup TLS key/certificate
as the enumerated vault trust anchor, validates HTTPS against that certificate,
initializes persistent PebbleDB with one automated test recovery share and
requires OpenBao's declarative file audit. Recovery and initial root custody
stay outside container mounts. A single bootstrap checkpoint preserves the init
response before splitting recovery/root records; interrupted custody capture
fails closed instead of resetting an initialized vault.
File and parent directory fsync protect local create/rename/unlink custody.
There remains a non-atomic window between remote initialization and capture of
its response; a host crash there can require independent vault recovery.

OpenBao's random API issues the PostgreSQL admin, PostgreSQL runtime and Valkey
passwords (32 bytes/64 hex characters). KV v2 persists provisioning version 1 and
a runtime-only projection at version 1. CAS=0 prevents overwriting existing or
deleted records. Schema/version/projection changes require a separately reviewed
rotation/migration; startup rejects them rather than changing service passwords.

Separate AppRoles retrieve and validate those records before either consumer
starts. Provisioning reads the provisioning path. Runtime reads the runtime path. Neither
may write secrets, use random APIs or manage vault configuration. Scoped access
tokens are revoked when their operation exits. The initial root is revoked and
its local checkpoint removed only after scoped retrieval and service readiness;
its unusability is confirmed. Retry after revocation uses the scoped identities.

The fixture may automatically unseal its owned vault using its retained local
share on an explicit `up`. Secret reads against a sealed/unavailable/denied vault
fail; private password delivery files are never used as a retrieval fallback.
Service AppRole SecretIDs expire after 24 hours. Service tokens have a
15-minute maximum. Developer and local issuer tokens have a 15-second
maximum. Clients verify the expected policies and lifetime, then revoke
usable grants even on policy mismatch. Expiry fails closed. The separate
[rotation exercise](SECRET_ROTATION.md) qualifies renewal and fresh one-use
identities only for its disposable registry reader. Normal service roles and
the 30-day server certificate have no automatic renewal.

## Delivery and limits

Host custody directories are private 0700, files 0600, same-user custody; private reads reject
symlinks, nonregular files and >64 KiB metadata. OpenBao/config/data/audit mounts
exclude root/recovery/AppRole files and service passwords. PostgreSQL receives
an admin password file, Valkey a private ACL config; runtime role setup uses
stdin. Service passwords and tokens never appear in argv or container environment
metadata. Each service sees its own read-only delivery directory. The host unlinks the
file after readiness, startup failure or loss of the startup process. Session
tmpfs retains vault authentication and TLS custody through service restarts.
Losing that session requires a fresh disposable instance. Use a distinct
RUNASMIDJA_STACK_ID after freeing the fixed ports. Existing resources with
missing ownership records fail closed. Memory and swap erasure are unqualified.

Private/internal network, loopback-only publications, 512 MiB/1 CPU/128 PID service
limits and a 64 MiB cache apply. PostgreSQL 19.0 uses SCRAM host authentication
including localhost. The startup command fixes the authentication file in the
read-only image before opening a listener. The client verifies its path,
ordered peer/SCRAM rules and password verifier format before creating the
application role. The runtime role is nonadministrative. Valkey's default
user is off. The application ACL uses the key pattern `runasmidja:*`.
Valkey application commands: `GET`, `SET`, `DEL`, `PING`, `PTTL`.
New containers use 1 MiB k8s-file log rotation; qualification reads only the
latest 2,000 records with a 1 MiB aggregate capture cap. The separate
synthetic rotation test allows 2 MiB for a successful flood witness and
then requires the specific output-limit error with a 128-byte cap. Child stdin is capped at
64 KiB, stdout/stderr are drained concurrently, and limit/deadline failures
terminate and reap the child group while its leader remains unreaped. Successful
reaped children are never signalled again; general process capture does not
claim cleanup of detached descendants. Public builds use an owned cgroup for
that boundary. Public image SBOM capture has a separate
16 MiB/900-second budget. Private creation/replacement limits apply before writes.
Live OpenBao audit is a 16 MiB tmpfs, never an unbounded host bind. Qualification
and stop take bounded snapshots into two private regular files, each at most
16 MiB, rejecting symlinks/devices/FIFOs. This retains finite audit history;
a full sink can deny vault operations, and abrupt host/container loss can lose
the live tail. It is not production durable audit retention. Private custody
retry reads resync both file and parent before using visible checkpoint data.
Namespace-private audit/socket/tmp tmpfs directories use sticky mode 1777 for
the supported Podman mount parser; audit files remain owner-only. PostgreSQL
runs as UID/GID 999 on a read-only root without capabilities. Its independent
qualification verifies UTF8/C.UTF-8, no compiler/Perl/gosu runtime, incorrect password denial for both
roles and 20 startup denials with the expected error and unchanged test data.
These include wrong versions, symlinks, extra marker bytes and a FIFO. These checks run in full local service qualification before pushing.
PostgreSQL/Valkey transport remains plaintext in the disposable local fixture.
Production TLS, independent encrypted quorum recovery, HA, leased credentials
and certificate/identity rotation are separate later owners.

`stack_qualification.py` injects an interruption after actual vault issuance on
its first empty-state run, then tests sealed/denied/bad-CA paths and retry.
Every run tests revoked-root restart, actual outage, denied runtime identity,
vault version reuse, PostgreSQL persistence, role/auth/path/ACL denials and
real wrong-label fixture/stop denials and in-memory credential/recovery/TLS
disclosure scans of container metadata/logs, PID 1 environments and vault audit.
The local qualification user needs read access to those owned processes in /proc. Repeated
runs preserve data and say when initial empty-state evidence was previously
established. The v0.7.0 smoke checks explicit deletion and observes a second write
expire using PTTL and GET. Stop a retained v0.6.0 stack before its first
v0.7.0 startup so the cache can read the upgraded ACL on restart.

Remote images stay digest-pinned in deploy/podman/images.json; its local PostgreSQL
marker resolves only to the receipt-bound immutable image ID. Product Rust/crates,
GitHub tooling, service images and SDKs are checked weekly; local OS/Podman
packages follow daily Tumbleweed updates. Freshness also checks the official
PostgreSQL source checksum and current Wolfi base index; drift requires review,
not an automatic pin update. The optional Meilisearch fixture remains future work.
The [hosted SDK exercise](../hosted/runasmidja-openbao/README.md) uses a
fresh server certificate with an IP SAN, server authentication usage and
`CA:FALSE`. Older fixtures retain their identity and may be incompatible
with the SDK. No silent certificate replacement.

## Optional Wolfi health probe (available since v0.2.1)

Run `python3 scripts/qualify_probe_wolfi.py` locally. It admits the exact signed
static base, builds/scans the COPY-only image and tests the bound executable
with actual kernel resource/capability checks and an ephemeral loopback port.
No vault/database/cache data is touched. Native/scratch remain supported
regression profiles; see the [recipe](../deploy/podman/probe/README.md).

## Valkey profile rollback (v0.2.2)

Default `RUNASMIDJA_VALKEY_PROFILE=wolfi` admits the exact public Chainguard
Valkey digest. `official` selects only the previously reviewed official digest;
unknown profiles fail. There is no arbitrary image override or transferred
unsigned exception. Both profiles run fresh scans before service startup.
See [identity, inventory and access](../deploy/podman/valkey/README.md).

The new fixture has separate custody/data; the previous fixture remains intact.
Do not copy vault credentials, reset volumes or run both profiles concurrently:
ports are shared. To qualify the preserved previous fixture, then return:

```sh
python3 scripts/stack.py stop
RUNASMIDJA_STACK_ID=v02-admission-ready RUNASMIDJA_OPENBAO_PROFILE=official RUNASMIDJA_VALKEY_PROFILE=official python3 scripts/stack_qualification.py
RUNASMIDJA_STACK_ID=v02-admission-ready RUNASMIDJA_OPENBAO_PROFILE=official RUNASMIDJA_VALKEY_PROFILE=official python3 scripts/stack.py stop
python3 scripts/stack_qualification.py
```

Qualification validates the actual version, nonroot/read-only configuration,
kernel memory/CPU/PID/capability restrictions, wrong-auth/command/key denials,
real bounded maxmemory eviction, outage and restart with cache nonpersistence
and unchanged OpenBao credential versions. It grants no administrative ACL
commands. v0.7 added the measured countdown and expiry check. This is a disposable local fixture,
not production cache migration, TLS, high availability or a website feature.

The service fixture rejects real/effective UID 0 and checks the selected Podman
engine's rootless flag before each operation, including stop and bounds upgrade.
Engine-info failure or unexpected output blocks work. Startup/locking check
before custody creation; qualification also rejects container UID 0 independently.
The official Valkey profile is restricted in selection, admission and entrypoint
handling to the validated `v02-admission-ready` instance; another stack ID fails
before custody creation or image building. These checks trust the local engine
and CLI under the development fixture's existing trusted-host model.

Builds and probe workflows also use the neutral `podman_guard.py` boundary,
including archive export and image import/inspection. The public build checks
its explicit local engine before entering Podman unshare. Its isolated worker
then verifies the nonroot host UID mapping and owned cgroup; namespace UID 0 is
not host root. The repository AST gate rejects new raw host Podman command paths.
The shared guard participates in the PostgreSQL recipe fingerprint, so changing
it requires a new admitted build. Existing containers must be explicitly
recreated through ownership/mount-checked maintenance; data is never reset.


## OpenBao Wolfi profile and same-version rollback (v0.2.3)

The heading preserves historical links. The current images have independent admission evidence.

Default `RUNASMIDJA_OPENBAO_PROFILE=wolfi` selects the locally admitted static
upstream executable on Wolfi. `official` selects only the exact signed upstream
image. Unknown values fail before fixture custody is created. The source pins
in images.json remain official; `fixture_images()` resolves the selected profile
and private image receipt before admission. See the
[recipe, provenance and limits](../deploy/podman/openbao/README.md).

The v0.10.1 fixture and build caches are separate from previous custody.
Do not point current binaries at old beta volumes or vault state. Use the
corresponding historical checkout and its still-valid admission policy to operate
an older retained fixture; current startup defaults to v0101-services. Historical
rollback evidence belongs to v0.2.3, not these refreshed images. Current official
OpenBao rootfs findings block runtime admission, including switching to it.
The switch helper preflights admission before stopping services. Do not waive
OS-package findings to obtain a rollback PASS. Its current instance restriction
includes v050-current, v080-delivery, v090-services and v0101-services.
Retry failed or interrupted checkpoints. Preserve custody.
See the [development-only approval](DEVELOPMENT_IMAGE_POLICY.md).

Full qualification checks actual static executable, Wolfi base, nonroot/capability
and kernel limits, then fills the disposable audit tmpfs. Even after the filler
reports ENOSPC, the current audit file may have writable space at the end of
its last allocated page. Up to eight already-forbidden reads consume that
space. The test verifies the page boundary and requires audited reads to
fail with a server error. A failing write may leave a partial audit record. Removing only the owned fill file restores
scoped access. This is finite disposable audit evidence, not durable retention.
Built-in KV/AppRole and PebbleDB are tested; external plugins are unqualified.
The OpenBao root filesystem is read-only. Its private data directory
and bounded audit tmpfs accept writes. The configuration is mounted read-only.

PostgreSQL and OpenBao each use a private artifact lock. For both,
direct and automatic builds share an exclusive global cache lock; receipt and
archive readers hold shared access through validation/scanning. Competing builds
wait without modifying each other's candidates. Automatic callers recheck a
completed receipt after waiting. Do not delete `artifact.lock` or reset cache
custody to interrupt work; stop the owning process normally. Kernel locking
releases on process exit. See the [cache contract](../deploy/podman/openbao/README.md#concurrent-cache-custody).


Scan evidence now uses per-service transactions and immutable image/content-keyed
snapshots. Use the [exact-snapshot export procedure](IMAGE_EVIDENCE.md);
old fixed-name local reports are historical and are not updated or accepted
for current export. Probe annotations and qualification records use the same
publication contract.

## v0.5 fixture checks

The fixture stores the network ID and subnet settings and the volume creation
time and mountpoint in private owner-only receipts. Existing containers must
match their selected image and expected creation arguments. Effective Podman
mounts, network membership, port bindings, CPU, PID and memory limits are
checked before reuse. Stop checks all three services before the first stop and
addresses inspected containers by immutable ID. Database and vault data remain
in place when a check fails. The fixture lock covers cooperating callers.

Preserve state for inspection if creation was interrupted before receipt
publication. A same-name network or volume with a different identity requires
explicit recovery. Earlier fixtures retain their own release checkout and state.
Use the [current qualification commands](../release-notes/v0.10.1.md) for the
real quota drift test and service checks.
