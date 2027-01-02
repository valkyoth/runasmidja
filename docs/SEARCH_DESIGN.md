# Search Design

v0.20.0 implements offline operation lookup and a portable saved-metadata
contract. The two hosted profiles run against synthetic fixtures. Live
search, accounts, browser-local recipe storage and hosting remain planned.

## Try it locally

In [the demo](../README.md#local-quick-start), open **Help**, enter
`base16` and choose **Find**. The native equivalent is

```sh
printf %s base16 | cargo run --locked --offline --quiet -p runasmidja-cli -- --find
```

Both clients return the first match in the [installed catalogue](OPERATIONS.md).
Each descriptor supplies its ID, display name and literal aliases.
`base16` finds the decoder. `encoder` finds `hex.encode`. The reference
inventory includes planned operations that cannot appear as installed.
Lookup leaves decoder input and output alone. Editing the query or closing
Help clears any preview controls. A match grants no execution authority.

## Current saved-metadata contract

The [v1 examples](api/search-v1.json) show the same request and page shape
for both profiles. [Message rules](api/README.md#search) specify exact limits.
`runasmidja-search-host` is a std-only selector. Test either build without
containers, service keys or any third-party Rust crates.

```sh
cargo test --locked -p runasmidja-search-host --no-default-features
cargo test --locked -p runasmidja-search-host --all-features
```

| Runtime selection | Build | Candidate behavior |
| --- | --- | --- |
| `repository` | Always available in the contract host | Current snapshot, ascending object ID |
| `meilisearch` | Requires `meilisearch-contract` | Provider relevance order, possible lag or missing hits |

The feature installs no SDK or service. Unknown or uncompiled selections
return `unsupported_search`. A snapshot inconsistent with the selected
adapter fails. Neither failure initiates a fallback. The portable facade
has no dependency on the selector.

### How a page is built

1. A trusted host authenticates the principal and chooses the workspace. It
   checks the selected profile, membership, authority revision and index
   watermark before sending a query. An adapter must change the watermark on
   replacement or reorder, including a switch to an equivalent backend.
2. The adapter returns at most 64 candidate workspace, ID and revision
   triples. This checkpoint covers one complete window. A larger window
   fails before object reads. There is no claim of exhaustive search over
   larger data sets. The real adapter must bound the fetch itself.
3. [The application](../crates/runasmidja-application/src/search.rs) reads the
   current record in that scope. It requires the same principal, workspace,
   ID and revision, object read access, explicit publication approval and
   nonsensitive classification. It validates the title and repeats the
   literal match. Deleted, denied, foreign, stale, invalid and duplicate
   hits are omitted. Only visible hits affect pagination.
4. An additional authorized hit permits a new handle. The server holds a
   private bookmark with the exact query, limit, actor, profile, versions,
   visible ID/revision order and position. Every page checks these again.
   A changed window or expired handle requires a fresh search. All errors
   discard the page. A final version and membership check guards publication.
   The host must store a successful bookmark before returning its handle.

The fixture uses predictable synthetic handles and a single volatile slot.
It tests the binding only. v0.113.0 must provide a
bounded, expiring, session-scoped store and unpredictable unique handles from
a maintained OS randomness source. Do not retain queries in logs, durable
storage or shared caches. Authority versions must advance on access,
classification and data changes. Real transaction isolation, timing,
resource ceilings, secure erasure and revocation races still need evidence.

## Hosted delivery sequence

| Owner | Required evidence |
| --- | --- |
| v0.111.0–v0.113.0 | Workspace authority, current PostgreSQL metadata, cursor custody and actual deletion or revocation |
| v0.114.0 | Atomic projection, bounded outbox and deletion replay |
| v0.115.0–v0.116.0 | Optional private Meilisearch service, OpenBao credentials and real task completion |
| v0.117.0–v0.118.0 | Stale-index denial, backend switching, explicit fallback, outage and rebuild |
| v0.354.0 | Shared collection permissions through the same contract |

See [hosted milestones](releases/phase-e.md) and [collection integration](releases/phase-o.md).
The following sections describe the intended deployed behavior.

## Local and hosted search

The operation picker searches local descriptors in the browser. Browser-local
recipes/workspaces also search locally. Neither sends queries or content to a
hosted search service. Saved server recipes and collections use the application
API and an application-owned `SearchService` contract.

Implement and qualify both repository search and Meilisearch before 1.0.
Meilisearch is optional to deploy, with implementation scheduled from the start.
Repository mode works without a Meilisearch process, client dependency or key.
Measurements guide which backend operators enable and its resource ceilings.

## Contracts and crates

Portable requests, responses, query bounds, opaque cursors and capabilities
live in `runasmidja-ports`. Application use cases enforce permissions.
Keep the contract no_std and use bounded/fallible alloc only in
the separately qualified profile that needs it. Implement repository search in
the database adapters and extract `runasmidja-search-meilisearch` as a std adapter.

An optional Cargo feature admits the Meilisearch adapter only in hosted builds.
A runtime selector chooses `repository` or `meilisearch` when compiled support
exists; unsupported configuration fails clearly. UI/API contracts and persistent
recipe schemas do not depend on the selected provider. Publish capabilities
for ranking, typo tolerance, query syntax and freshness; do not promise equal
rank ordering. Provider filters, SDK DTOs and native cursor syntax stay private.
Bind cursors to principal/workspace, query, backend and revision/watermark;
reject incompatible cursors on a backend switch and let clients restart paging.

## Metadata and authorization

The future allowlist covers approved nonsensitive recipe and collection names,
descriptions, tags, categories, opaque IDs and revision or tenant identifiers.
Metadata can itself contain secrets: sensitivity classification and explicit
publication approval are required before projection. Exclude recipe bodies,
operation arguments, SecretRef values, inputs, outputs, decoded/decrypted text,
keys, tokens and raw user payloads. Do not assume a field is safe because it is
called a title or tag. Queries and raw task/error bodies are absent from logs.

The server owns tenant filters; clients cannot supply unrestricted provider
filters. Meilisearch returns bounded candidate IDs to the application. The
application rechecks current database permissions and revisions before
returning current metadata. Same-tenant object permissions matter as well as
tenant separation. Missing authority fails closed. Index results and cached
permissions never grant access.

Do not forward provider highlights, snippets, totals, facets or pagination
metadata that could disclose stale or forbidden documents. Produce visible
metadata and aggregates from currently authorized state, or omit unsupported
aggregates. Bound candidate scans and avoid unauthorized-hit-dependent error
details. Cover access changes during a request with a defined authorization
snapshot/revalidation rule. No browser gets direct search-service credentials.

## Index lifecycle and failure

Repository changes and a revisioned allowlisted outbox event commit in one
transaction. Process events idempotently with revision fencing, delete
tombstones, bounded retry and dead-letter diagnostics containing opaque IDs.
Track accepted asynchronous tasks through completion or failure before marking
an event applied. Reordered updates must not resurrect deleted/stale metadata.

The database remains authoritative. Rebuild from a consistent metadata snapshot,
replay events after its watermark, verify catch-up, then switch the active index.
Outbox payload retention must respect metadata deletion and sensitivity changes.
Index loss or outage cannot lose saved recipes. An explicitly configured
repository fallback uses the same authorization contract; reject stale backend
cursors. Backend selection/switching requires no domain-schema or UI rewrite.

## Deployment and verification

The maintainer reference profile starts a reviewed digest-pinned Meilisearch container
in rootless Podman, with bounded memory/disk/queue/time, private networking and
qualified TLS. Operators may also configure a compatible external endpoint.
The disabled profile starts none. The initial master key comes
from OpenBao before initialization. Service-issued API keys enter OpenBao before
delivery; provisioning, index writer and query reader are distinct identities.
The master key stays out of browser/API readers. See [secrets](SECRETS_POLICY.md).

Required evidence: actual PostgreSQL and Meilisearch conformance, both Cargo and
runtime profiles, offline operation search, malformed/oversized queries, poisoned
projection, partial transactions, crash/reordered replay, index lag, lost index,
key rotation, outage/fallback, backend switching and bounded pagination.
Cross-tenant and revoked same-tenant fixtures inspect hits, metadata, snippets,
counts and facets with a deliberately stale index. Mocks cannot qualify these
service claims. Include tested commits in the next maintainer assessment before release.

## Reviewed upstream basis

Meilisearch indexing uses asynchronous tasks; accepted work needs completion
tracking. See [task lifecycle](https://specs.meilisearch.dev/specifications/text/0060-tasks-api.html).
Tenant-token rules constrain queries but do not supply live Runasmidja object
authorization. See [tenant-token specification](https://github.com/meilisearch/specifications/blob/main/text/0089-tenant-tokens.md).
These motivate the outbox and database rechecks above; they are our design rules.
Credential scopes follow the [self-hosting security guide](https://www.meilisearch.com/docs/resources/self_hosting/security/basic_security).
Review current client/server compatibility and licenses before admission.
