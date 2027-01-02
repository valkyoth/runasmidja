# Security Controls

Signed history runs through v0.10.0. The [current review](review-2027-01-01.md)
records automated and live checks. v0.10.1 still needs a maintainer pentest.

| Control | Status | Enforcement/evidence |
| --- | --- | --- |
| Portable default graph | Implemented | Nine always-no_std crates, bare-metal/Wasm checks, no external runtime crates |
| First-party unsafe prohibition | Implemented | Workspace forbid lint plus crate attributes |
| Code size | Implemented | scripts/check_repository.py, rejection tests, hard 500-line limit |
| Seed accounting | Implemented | [v0.13.0](releases/v0.13.0-scope.md) shared work, live reservations, explicit EOF, checked progress, native and emulated vectors |
| Integer overflow | Implemented | Release overflow-checks, abort policy |
| Dependency/source/license policy | Configured | deny.toml, Cargo.lock, audit gate |
| CI action provenance | Live SHA enforcement enabled; maintainer accepted v0.3.0 | Platform `sha_pinning_required=true` verified 2027-01-01; read-only live policy checker; full commit pins and weekly Actions Dependabot; reusable workflow coverage remains repository checks/review |
| Tool provenance/freshness | Configured | Exact archive SHA-256 and versions; live freshness workflow |
| Verified tool compilation | Implemented; maintainer retest accepted | CI compiles exact verified archive offline; corrupt/offline/traversal regressions |
| Wolfi static probe qualification | Implemented; maintainer accepted v0.2.1 | Signed base/platform, exact archive/executable binding, live kernel limits/capabilities, owned cleanup; native/scratch regressions |
| Fixture image provenance/inventory | Implemented; v0.2.0 accepted, v0.2.2 maintainer accepted | Signed OpenBao/Wolfi index-to-leaf binding, signed Wolfi Valkey index (exact official exception only for rollback), source-built PostgreSQL config/layer binding, per-image inventory and UNKNOWN/HIGH/CRITICAL rejection; strict admission plus explicit [development-only bundled-Go acceptance](DEVELOPMENT_IMAGE_POLICY.md); original PostgreSQL remains blocked |
| Public build containment | Implemented; maintainer retest accepted | Checked CPU/memory/PID owned cgroup and build-step limits, private 3 GiB store, pre-write 512 MiB atomic archive cap; actual build/kernel/tmpfs and failure regressions |
| Public SBOM privacy | Implemented; maintainer retest accepted | Known host-root/URI/traversal detection in parsed keys and values; explicit module-name compatibility and privacy limits; see [evidence policy](IMAGE_EVIDENCE.md) |
| Scanner completion and build publication | Implemented; maintainer retest accepted | Nonzero scanner exits always reject; findings evaluated only after completion; candidate scan/import/identity checks precede final receipt; failure/retry and previous-artifact preservation regressions |
| Process cleanup identity | Implemented; maintainer retest accepted | No signal after leader reaping; real flood/deadline/pipe-descendant regressions; dedicated build cgroup |
| Child/log/audit resource bounds | Implemented; maintainer retest accepted | Concurrent child budgets/kill/reap, 1 MiB log rotation, 16 MiB live audit tmpfs, two bounded no-follow snapshots; real Podman bounds qualification |
| Local custody durability | Implemented; maintainer retest accepted | File and parent fsync for create/rename/unlink, fault regressions; remote init/local capture remains non-atomic |
| GitHub CodeQL | External setting required | GitHub Default setup only; no advanced workflow |
| Local secret isolation | Implemented harness | Login-session tmpfs, service-specific read-only delivery mounts, parent-death cleanup |
| Credential rotation | Private two-epoch exercise | [One-use login, renewal, restart, audit refusal and epoch fencing](SECRET_ROTATION.md) |
| Project secret references | Development exercise | [One scoped borrow](SECRET_REFERENCES.md), versioned KV, private registry separation, real expiry and revocation |
| Hosted OpenBao SDK | Development exercise | [Separate adapter](../hosted/runasmidja-openbao/README.md), exact profile before token use, private root, real self-revocation and replay denial |
| OpenBao test bootstrap | Implemented harness | TLS validation, declarative audit, KV v2, AppRole, root revoke |
| OpenBao source for all project secrets | Implemented for v0.2 fixture passwords; wider policy pending | Vault-first random/KV issuance and scoped reads; v0.8 startup delivery qualified in the disposable fixture, v0.9 qualifies local build/release identity; see [policy](SECRETS_POLICY.md) |
| Search optionality and authorization | v0.20.0 development | Offline CLI and worker. Both [hosted contract fixtures](SEARCH_DESIGN.md) check current metadata, membership, cursor binding and revocation. Live storage, index, outbox and deployment evidence remain v0.113.0–v0.118.0 work |
| PostgreSQL/Valkey test controls | Implemented harness | Runtime DB role, cache ACL/prefix/TTL/memory, loopback ports |
| Release metadata readiness | Released v0.10.0 | Scoped identities, target observations, single-parent lineage, Git tree binding and per-inventory SHA-256; maintainer review required. [Contract](RELEASE_EVIDENCE.md) |
| Workflow reference admission | Released v0.3.0; maintainer pentest PASS | Bounded structural YAML for both suffixes, remote commits, container digests and reviewed recursive local references; [policy and limits](WORKFLOW_POLICY.md) |
| Portable graph enforcement hardening | Released v0.4.0 for the disposable foundation | Reviewed dependency/feature profiles, independent/joint compiler consumers, real negative fixtures; [limits](CARGO_POLICY.md) |
| Fixture ownership/drift | Released v0.5.0 | Project/service/instance labels before network/volume/container reuse and stop; pinned image ID checked. Expected launch settings and effective mounts/limits/ports/network checked; network and volume identities retained privately. Host administration remains trusted |
| Wolfi Valkey fixture | Implemented; v0.2.2 maintainer accepted | Exact version/base, auth/ACL/key denials, real eviction, kernel restrictions, outage/restart/nonpersistence and preserved-instance-only official rollback; nonzero host/container UID and selected-engine rootless enforcement |
| Valkey expiry evidence | Released v0.7.0 | Prefix-scoped PTTL, decreasing positive lifetime, missing-key and nil GET witnesses on the same connection |
| Service lifecycle and forwarding | v0.11.0 development | Repeated starts, late readiness denial, private HTTP loopback and proxy outage tests. See [limits](../deploy/podman/fluxheim/README.md) |
| Probe parsing and custody | v0.10.1 candidate | One connection deadline, strict health request shape and exact replies, owned scratch and Wolfi processes |
| Vault and database | v0.10.1 candidate | Private TLS 1.3 trust, no key logging, policy and grant bounds, immutable PostgreSQL authentication rules, 20 denial profiles |
| Evidence integrity | v0.10.1 candidate | Bounded strict JSON, unique scan references, archive locks, Cargo graph comparison and explicit review fields |
| Cryptographic transition | Planned | [Post-quantum inventory, policies, interoperability and restore](POST_QUANTUM.md) |
| Recipe guidance | Planned | [Local manual path, isolated optional inference and draft-only proposals](GUIDED_RECIPES.md) |
| Hex operation | Local development | [Scope](releases/v0.14.0-scope.md) with native/Wasm parity, bounded staging, explicit run, terminal deadline, failure and recovery |
| Application client | Local profile | [v1 control metadata](api/README.md), checked spans, typed revisions and single-use local approval |
| Local linear recipes | v0.24.0 development | [Admission, one budget, private staging and atomic result](api/linear.md). Public synthetic data only |
| Hosted API and general recipes | Planned | [Web API](WEB_API.md), recipe, worker, provider and recovery milestones |
| Smoke evidence integrity | Implemented; maintainer retest accepted | Optimization-safe checks, actual child's announced ephemeral port, bounded/flushed readiness and pre/post liveness and optimized actual probes |
| Browser origin-compromise boundary | Local seed policy tested in Chrome, full profiles pending | Separate local/remote origins, independently verified signed offline/network-disabled profile and exact document/worker headers with [versioned owners](BROWSER_SECURITY_PROFILES.md) |

A configured workflow is not evidence that GitHub settings or remote CI passed.
A local service smoke test is not a production security assessment. See
[threat model](threat-model.md) and [testing](testing.md).

Build/probe follow-up (v0.2.2, maintainer accepted): all host Podman command paths
share the rootless guard, including archive export and PostgreSQL import. The
build checks its explicit local engine before unshare; its namespace worker
requires the nonroot host UID mapping and owned resource cgroup. The Python AST
gate prevents accidental raw command paths, not arbitrary hostile source changes.


The released v0.2.3 development fixture adds signed-input/static-binary Wolfi OpenBao
assembly, exact exported-archive admission and explicit same-version retained
vault switching. Actual audit-full refusal/recovery is qualified. These controls
retain trusted-host custody and finite audit limits; they are not production
vault recovery or external plugin qualification; automated evidence alone does
not attest pentest PASS. See the
[bounded scope](releases/v0.2.3-scope.md).

The v0.2.3 maintainer retest accepted `11f92bc`: global artifact and per-service
evidence locks, immutable snapshots, canonical exports, descriptor custody,
strict JSON/Unicode, resource budgets and known-path detection have tested
remediation. This is bounded fixture/evidence assurance, not production approval;
see [assessment](../security/pentest/v0.2.3.md). GitHub passed and v0.2.3 is signed/tagged.

The [Cargo gates](CARGO_POLICY.md) and [fixture checks](local-stack.md#v05-fixture-checks)
have separate evidence. Production deployment, live GitHub private roles and
artifact-provenance qualification remain pending.
