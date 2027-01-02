# Runasmidja Implementation Plan

Signed through [v0.10.0](../release-notes/v0.10.0.md). The
[v0.10.1 maintenance candidate](releases/v0.10.1-scope.md) is under review.
The [foundation review](review-2027-01-01.md) lists measured behavior and
remaining gaps. The [version plan](VERSION_PLAN.md) tracks the current development checkpoint.

The goal is a complete modern CyberChef-style online website, reusable Rust
engine and durable public API. Users visit a normal hosted website; ordinary
transformations execute in a real Dedicated Worker in their browser without
an account, database or payload upload. Explicit remote execution uses isolated
Linux workers. Saving and sharing are independent permissions.

The [Web API contract](WEB_API.md) comes first for hosted behavior.
The website and third-party clients share documented endpoints and use-case
tests. The offline client runs corresponding commands locally. v0.16.0 owns
the portable messages and v0.29.0 owns the first loopback OpenAPI subset.

The [release plan](RELEASE_PLAN.md) assigns 400 bounded minor passes through
0.400.0. Additional passes close every mandatory gap before 1.0. The original
240-pass bundle remains preserved in [reference](reference/workbench-plan/README.md).
Every original source version maps to one or more Runasmidja owners in phase
JSON records. Multi-algorithm work is split rather than hidden in a broad title.
The [gap reconciliation](gap-reconciliation-2026-10-03.md) records verified gaps,
corrections and original version owners. [Current numbering](VERSION_PLAN.md) supersedes its phase P assignments. All 240 reference acceptances remain,
with additive strict verification and the [G0–G7 contract](VERIFICATION_GATES.md).

Use the [development loop](RELEASE_RUNBOOK.md). Each version is one tested
local commit with its scope, checks and limitations. Continue in order.
At a review break give the maintainer the exact range, including the last
signed release for cumulative assessment. A checkpoint confers no release
authority. The maintainer decides acceptance, pushing and tagging.

The [browser security profiles](BROWSER_SECURITY_PROFILES.md) close the origin
threat-model gap: separate local/remote origins, independently verified signed
offline artifacts with network-disabled execution, and explicit document/worker
header owners from the seed through packaging. Workers alone provide no origin
compromise protection; no high-assurance browser support is claimed now.

## Engineering rules

- Pin current stable Rust 1.101.0, edition 2024/resolver 3. The compiler floor
  follows reviewed stable upgrades; no older MSRV is promised.
- Check upstream versions weekly and before dependency/tool changes. Keep
  exact lockfiles, immutable image references and workflow action commits.
- All code files stay at or below 500 lines, ideally below 300. No exception
  for generated executable code; split generation output as necessary.
- Pure contracts and small transforms use no_std/no allocation. Larger recipe
  and planning state may use no_std + alloc with fallible budgeted growth.
- First-party code forbids unsafe. Any future change requires an isolated,
  explicitly reviewed policy change and applicable safety evidence.
- Minimize dependencies by owning simple transformations and application rules.
  Qualify maintained providers for cryptography, compression and complex parsing;
  reducing dependency count must not override correctness or security.
- Keep framework, database, SDK, TLS and browser types outside portable APIs.
- Source every project-operated secret from OpenBao, including initial service,
  private Rust/build, CI and release credentials. Public builds need no secrets.
  Minimal vault startup/recovery trust has separate enumerated custody; see
  [secret lifecycle](SECRETS_POLICY.md). The v0.2.0 fixture implements vault-first password issuance; v0.8.0 qualifies temporary delivery for the disposable login-session fixture.
- Test every admitted behavior, malformed path, resource limit and lifecycle.
  Tests, security docs and release notes arrive in the same implementation pass.
- EUPL-1.2 applies to project code. External asset/code rights are reviewed
  independently, including models, tables, signatures, fonts and fixture corpora.

## Crate setup and extraction plan

The [workspace](../README.md#workspace) includes a portable message model,
application commands, the kernel and seed hosts. Reserved HTML and crypto
leaves keep the extraction boundaries explicit.
Extract the following only when real behavior needs ownership:

| Crate family | Responsibility | Profile |
| --- | --- | --- |
| runasmidja-core | IDs, limits, checked offsets, value kinds, structured errors | no_std/no alloc |
| runasmidja-operation | One descriptor, typed ports, arguments, execution class | no_std; optional alloc |
| runasmidja-recipe | Versioned IR, control regions, validation, migrations | no_std + alloc |
| runasmidja-linear | Typed linear execution, private staging and host checkpoints | no_std + alloc |
| runasmidja-engine | Cooperative deterministic scheduler, byte credits, cancellation | no_std + alloc |
| runasmidja-application | Use cases, EngineClient semantics and metadata projection | portable |
| runasmidja-ports | Secret delivery and SearchService | no_std/no alloc |
| runasmidja-search-host | Hosted profile selection and contract fixtures | std only |
| runasmidja-api-model | Wire DTOs, lossless offsets, schema negotiation | portable |
| runasmidja-ops-* | Encoding/text/format/archive/crypto/forensics/media packs | smallest applicable profile |
| runasmidja-compat-cyberchef | Pinned recipe dialect, import/export and bounded interpreter | portable |
| runasmidja-html | Inert formatting and owned web-boundary contracts | portable core + host adapter |
| runasmidja-crypto | Purpose, versioned suites and provider policy, separate analysis and live security | portable core + qualified host adapters |
| runasmidja-cases | Bounded synthetic fixtures, revision-aware replay and comparison | portable, budgeted alloc |
| runasmidja-guidance | Catalogue explanations, typed proposal validation and change previews | portable, independent of generators |
| runasmidja-assistant-local | Optional isolated inference pack and cancellation | separately installed host adapter |
| runasmidja-postgres / runasmidja-mysql | Backend-owned migrations and repository conformance | std adapters |
| runasmidja-openbao | Latest reviewed openbao-sdk crate, AppRole and leases | std adapter |
| runasmidja-valkey | Optional bounded cache and invalidation | std adapter |
| runasmidja-search-meilisearch | Optional saved-metadata search and outbox consumer | std adapter |
| runasmidja-browser / runasmidja-web | Wasm worker bindings and accessible Rust DOM UI | browser host |
| runasmidja-server / runasmidja-worker | Control plane and isolated native execution | Linux/std |

No one-crate-per-operation rule. Split families when security dependencies,
provider footprint or review size justify separation. `lib.rs` exports;
`main.rs` initializes and delegates.

## Implementation order

The foundation covers local service provisioning, [temporary
delivery](releases/v0.8.0-scope.md), [local identity exchange](releases/v0.9.0-scope.md)
and [scoped source evidence](releases/v0.10.0-scope.md). v0.11.0 qualifies the
service lifecycle and official Fluxheim image. Record every TLS termination
even for the first health test. v0.12.0 adds a cryptographic inventory and
review triggers. v0.13.0 defines the seed's byte and work limits. v0.14.0
demonstrates the first transformation with an editable public example on native
and actual browser hosts. The [v0.15.0 inventory](reference/catalogue/README.md)
reconciles v11.5.0 against v11.7.0. v0.16.0 establishes the shared application contract.
v0.17.0 isolates the hosted SDK. v0.18.0 defines [project secret references](SECRET_REFERENCES.md).
v0.19.0 exercises [credential rotation](SECRET_ROTATION.md) for a disposable identity.
v0.20.0 adds offline catalogue lookup and a [portable search contract](SEARCH_DESIGN.md).
The hosted selectors use fixtures until persistence and authorization exist.
v0.21.0 keeps the [compiler](../crates/runasmidja-recipe/README.md) outside
the [fixed-buffer profile](CARGO_POLICY.md).
Investigate regex dialects, query languages, YARA, crypto, compression,
disassembly and OCR in separate feasibility passes before assuming providers.
Before SDK/provider admission, harden workflow/feature/target gates; before
reusing/stopping fixtures, qualify ownership/drift across containers/volumes/
networks. Admit minimal verified first-party pack loading before heavy browser
feasibility/providers; retain later extensibility work. Measure alpha performance
and freeze regression profiles rather than defer all limits to final qualification.

Common encodings precede execution stress, persistent artifacts and advanced
viewers. Optional hosted persistence/API work follows local contracts and adds
real PostgreSQL repositories, OpenBao database leases, Valkey
failure behavior, authentication, isolation and quotas. Production service TLS,
recovery custody and PostgreSQL beta-to-GA migration have explicit owner passes.
The [container and Fluxheim plan](CONTAINER_DEPLOYMENT_PLAN.md) proposes small
compatible Wolfi image follow-ups and requires actual Fluxheim reverse-proxy
tests from v0.11.0's health fixture through v0.129.0/v0.130.0/v0.133.0 and release
artifacts. Direct hosting remains a tested profile; one shared base does not
replace per-service security/runtime evidence. Meilisearch's preferred base is
qualified at its existing v0.115.0 admission, including disabled mode.
Actual artifact storage/transaction discipline precedes full whole-input/seekable
replay qualification. Cross-store publication follows repository/authorization
contracts. Public untrusted-job endpoints remain disabled until the integrated
server security gate, including kernel isolation/faults, admission, authoritative
fencing, destination-bound egress, TLS and recovery; early API work is private.
v0.106.0 defines minimal publication lease/fencing, v0.107.0 implements it on
real PostgreSQL, and v0.112.0 requires that tested primitive. v0.124.0 expands
heartbeat/retry/reclaim; local transaction tests at v0.80.0 do not prove hosted
SQL publication. Early private API tests cover only their existing interfaces;
absent later runtime suites stay pending with explicit numbered owners.

Implement repository search, transactional projection/outbox, the optional
Meilisearch fixture/adapter, live authorization rechecks and backend-switching
qualification immediately after hosted persistence and workspace authorization.
Both backends are required implementations/tests before 1.0; Meilisearch remains
optional to deploy. Local operation/recipe search stays local. Later shared
collections extend the same contract. See [search design](SEARCH_DESIGN.md).

Structured formats, archives, modern and historical cryptography, public keys,
forensics and media follow in narrow operation/provider passes. Full recipe
control flow includes backward jumps and bounded compatibility execution;
a DAG alone is insufficient. Plugin and provider replacement proof follows
mature contracts. Real MySQL tests and bidirectional logical migration drills
prove database independence before final qualification.

Detailed design gates: [execution/sensitivity](EXECUTION_CONTRACTS.md),
[browser/pack/performance](BROWSER_PERFORMANCE.md), and
[storage/migration/host security](STORAGE_HOST_CONTRACTS.md). Freeze exact scope,
numeric limits, independent fixtures, target graphs and evidence/test IDs before
each pass. A family acceptance closes only after all of its split owners qualify.

## Product and migration decisions

Use [guided recipes](GUIDED_RECIPES.md) to turn one public example into a
repeatable user test. By v0.41.0 a visitor should be able to run it, change a
step, understand a failure and recover using the keyboard. Capture the first
diverging step with bounded comparisons. Ship local explanations and
replayable synthetic cases independently of inference. v0.379.0–v0.385.0
test these paths and an optional isolated model against the same tasks.
A model can propose a draft only. Remote assistance requires separate approval
and post-1.0 scope. It never becomes a fallback for local help.

Follow the [post-quantum plan](POST_QUANTUM.md) from the first service and
format decisions. Preserve per-purpose identifiers, capability discovery,
minimum policy and migration paths before writing long-lived data.
v0.372.0–v0.378.0 qualify providers, transport, identity, migration and
distribution independently. Record unsupported legs explicitly. The final
qualification phase starts at v0.386.0 and checks both migration and
assistance claims against the actual artifacts.

## Acceptance inventories

The [reference captures](reference/catalogue/captures.json) bind immutable
commits. Keep operation IDs, aliases, argument defaults and target gaps
separate from tested conversion and error semantics. Include the supplied
certificate-bundle delta after verifying its source. Later upstream drift has a
separate reviewed backlog and never silently changes frozen 1.0 scope.

Maintain five independent reports: operation coverage, argument/semantic
coverage, whole recipes, workbench features and execution targets. An operation
name, compile-only Wasm build or native-only workaround never closes browser
parity. A safe difference needs explanation and evidence; it cannot hide deleted
analysis functionality. No exact operation count is invented at bootstrap.

## Replacement and portability contracts

Database contracts specify revision concurrency, transaction boundaries,
authorization, deterministic pagination, lease fencing and idempotency.
PostgreSQL-specific SQL/JSON/indexes stay behind its adapter. Bulk payloads
belong to a separate artifact store; staged immutable objects, SQL manifests,
outbox and reconciliation bridge the two stores. MySQL qualification tests the
same semantics on real containers and preserves a tested rollback path.

Separate HTML generation, inbound/outbound HTTP, native TLS and database TLS.
Vef and Brynja integration must consume verified current APIs when ready;
default builds require no sibling directory. The openbao-sdk crate has its own HTTP/TLS
transport: isolate and inventory that replacement risk, rather than pretend it
already uses a Runasmidja connector. Browser Fetch/HTTPS remains browser-owned.
A second adapter and shared contracts prove boundaries even when siblings are
not ready; real integration is never claimed from mocks.

## 1.0 and later platforms

1.0 requires complete declared website/API behavior, supported-browser tests,
security assessment/remediation, no_std graph checks, exact-artifact provenance,
accessible workflows, independent provider vectors, resource/cancellation
measurements and executable deployment/upgrade/recovery documentation.
PostgreSQL 19 must be GA and current supported services must be qualified.

Post-1.0 GUI work: Linux, Windows, BSD and macOS desktop; Android/iOS mobile.
Keep platform handles, files, secure storage and updater policy in adapters.
Aesynx is conditional future work requiring runnable APIs; no support claim now.
