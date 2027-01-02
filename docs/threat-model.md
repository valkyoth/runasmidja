# Runasmidja Threat Model

Status: foundation threat inventory; product controls are planned unless marked
implemented in [security controls](security-controls.md).

Assets: input/output payloads, cryptographic keys, saved recipes, workspace grants,
secret leases, artifact manifests, job integrity, resource availability and
release provenance. Inputs, recipes, links, names, query expressions, formats,
plugins and rendered results are untrusted, including when processing locally.

The [loopback seed](releases/v0.14.0-scope.md) processes public sample
data only. The caller trusts the checkout, compiler, host and browser.
A random loopback port limits accidental sharing. It cannot authenticate
local code or protect against an earlier compromised service worker.
Input and output can persist in browser/process memory. A Dedicated Worker
keeps execution off the UI thread. The origin can still read page data.
External service images are unnecessary for this path.

[Linear recipes](api/linear.md) run only installed operations. Browser and
CLI options are public, including the byte mask. Arguments can be visible
in process listings. A programmatic caller is trusted to obtain explicit
approval. Staging prevents incomplete publication and offers no memory
erasure guarantee. No engine result may be used as markup or a command.

| Boundary | Main threats | Required evidence |
| --- | --- | --- |
| Browser import/render | XSS, hidden effects, secret persistence, malicious links | Inert output, capability preview, no autorun/upload, real browser negatives |
| Browser code origin | Compromised origin/CDN/deployment account/JavaScript reads input or replaces worker/policies | Separate local/remote applications; independently verified signed immutable offline bundle plus network-disabled host for high assurance; document/worker CSP, Trusted Types, COOP/COEP/CORP, framing and permission negatives |
| Operation execution | Expansion, parser/provider faults, algorithm confusion | Independent vectors, budgets/fuzz/partition tests, explicit revisions |
| Scheduler/control flow | Loops, join deadlock, stale result, cancellation race | Tiny-credit tests, total-work caps, generation fences, hard termination |
| API/authorization | IDOR, CSRF, session replay, quota bypass | Object checks, tenant denial suite, origin/CSRF and aggregate limits |
| Native egress | SSRF, rebinding, redirects, credential forwarding | Resolution/connect checks, IPv4/IPv6/private/metadata deny corpus |
| Artifact/database | Partial publication, traversal, stale worker, lost revisions | Staging/fencing, symlink-safe namespace, transaction/crash/restore tests |
| Cache/search | Cross-tenant inference, stale grants, poison, secret indexing | Scoped keys, authoritative auth, completed manifests, outage/rebuild tests |
| OpenBao | Root leakage, broad grants, expiry, bootstrap/audit failure | Scoped AppRole, root revoke, TLS, rotation/recovery and denials |
| Initialization/build secret supply | Local fallback, CI claim confusion, persistent delivery leaks, sealed-vault dependency cycle | Bao-first provisioning, enumerated startup trust, scoped CI exchange, tmpfs cleanup, source/version provenance |
| Plugin/media | Ambient origin privileges, runaway code, host-call escape | Separate memory/workers, import allowlist, isolated previews, killability |
| Optional local assistance | Prompt injection, malicious weights, covert disclosure, stale edits | Verified data-only packs, no ambient input, isolation, independent validation, review and separate execution. Test model absence and manual fallback |
| Cryptographic migration | Recorded traffic, classical trust roots, silent fallback and restored stale policy | Per-hop negotiated evidence, purpose-bound minima, dual release verification, old-key retirement and mixed-generation restore drills |
| Supply/release | Stale vulnerable code, mutable actions/images, forged PASS | Hash/version policy, audits/SBOM, exact-source pentest, signed provenance |

No first-party crypto primitive is written to reduce dependency count casually.
Legacy analysis packs cannot affect TLS, authentication or application encryption.
Parsing, valid signatures and trusted identities remain separate states.

Default logs/metrics exclude payloads, keys, query contents and decoded outputs.
Opaque IDs are not authorization. Content hashes are not public capabilities.
No claim of full erasure from browsers, swap or backups is made.

Dedicated Workers isolate scheduling, not an input from the owning page. CSP
does not make a compromised origin trustworthy. Browser extensions and a
compromised browser/OS remain outside application defense. Hosted local-only
processing makes no classified-data assurance claim. The exact profile/header
contract and implementation owners are in
[browser security profiles](BROWSER_SECURITY_PROFILES.md).

The [guided recipe](GUIDED_RECIPES.md) and [cryptographic migration](POST_QUANTUM.md)
controls remain planned. The health probe is serial and repeated connections
can still occupy it. The fixture uses plaintext PostgreSQL and Valkey on the
private network. The same local account controls vault recovery and disposable
service credentials. Self-signed OpenBao certificates expire after 30 days
and service AppRole SecretIDs after 24 hours. Production
profiles must reject these shortcuts and implement separate lifecycle gates.
The v0.2 fixture obtains service passwords from OpenBao before consumer startup.
The preserved legacy fixture still uses locally generated credentials; it is not
silently migrated. The v0.8 fixture limits plaintext delivery files to service startup on tmpfs. Mandatory project
secret scope and custody are defined in [secret lifecycle](SECRETS_POLICY.md).
The [search contract](SEARCH_DESIGN.md) treats the index as untrusted.
The v0.20.0 fixtures check current revision, membership, per-object read
access and affirmative nonsensitive publication. They omit provider totals
and metadata. A trusted host still supplies the authority snapshot and
short-lived cursor custody. Query strings may themselves be sensitive.
Real storage isolation, timing, authentication and revocation remain open.

The [reviewed gap owners](gap-reconciliation-2026-10-03.md) add concrete closures
for workflow/graph admission bypasses, unsafe fixture reuse/stop assumptions,
unobserved cache expiry and unauthenticated report/artifact metadata. The v0.7.0 fixture exercises cache expiration on an authenticated
connection. Report and artifact trust retain separate qualification owners.
The [execution](EXECUTION_CONTRACTS.md), [browser/performance](BROWSER_PERFORMANCE.md)
and [storage/host](STORAGE_HOST_CONTRACTS.md) contracts require positive global
fuel, secret publication checks, supervisor cleanup, actual kernel fault evidence,
cross-store crash cuts and DNS/connect/redirect policy before support claims.

Workflow policy (released v0.3.0) treats YAML as untrusted structured input, bounds
parsing, and validates executable reference fields and reviewed local descendants.
Remote pinned content, shell commands, checkout mutations, parser installation and
policy edits still require trusted review. This is an accidental-regression gate,
not a sandbox for malicious repository authors. See [workflow policy](WORKFLOW_POLICY.md).

The v0.4 [development image policy](DEVELOPMENT_IMAGE_POLICY.md) accepts affected
upstream bundled-Go findings only in the private synthetic fixture. Compromising
that fixture remains a risk; no production or clean-inventory claim follows.
