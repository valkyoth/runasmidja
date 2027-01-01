# Security Policy

Runasmidja is security-sensitive data-transformation software. Inputs, imported
recipes, crypto, rendering, secrets, caching, database access, HTTP/TLS, plugins,
workers and supply-chain changes require threat review and executable tests.
Signed releases run through [v0.10.0](security/pentest/v0.10.0.md).
The [v0.10.1 candidate](docs/review-2027-01-01.md) awaits its own
[assessment](security/pentest/v0.10.1.md). The PostgreSQL 19 GA
fixture qualification passed its [scoped security assessment](security/pentest/v0.6.0.md).
The v0.7.0 Valkey expiry [assessment](security/pentest/v0.7.0.md) records a scoped PASS.
The [signed v0.9.0 release](docs/releases/v0.9.0-scope.md) covers build and release identities in the private fixture.
The [v0.8.0 assessment](security/pentest/v0.8.0.md) covers disposable fixture secret delivery.
The [development image policy](docs/DEVELOPMENT_IMAGE_POLICY.md) accepts only
upstream bundled-Go-library findings for the private synthetic OpenBao fixture;
it retains affected findings and does not change production release requirements.

The [development decoder](docs/releases/v0.14.0-scope.md) is a loopback
demo for synthetic input. Its local process, static assets and browser are
trusted. It has no production HTTP API, secure erasure or offline signature.

**Production remains blocked.** The current disposable OpenBao image retains
CVE-2026-116587 in go-jose v3.0.5. Keep real secrets and workloads out of
the test fixture. The [post-quantum migration](docs/POST_QUANTUM.md) and
[optional assistant](docs/GUIDED_RECIPES.md) are design work only.

Runasmidja targets a normal public website. Review findings against its actual
supported behavior, exploitability and trust boundaries, and choose controls
that a solo maintainer can operate. Rigorous reviews do not establish a separate
military assurance profile. Document not-affected and out-of-scope determinations
with evidence rather than silently disabling relevant security checks.

Report vulnerabilities privately through [GitHub private advisories](https://github.com/valkyoth/runasmidja/security/advisories/new).
Do not disclose exploitable details in public issues before remediation.

Run scripts/checks.sh, current freshness checks, cargo deny check and cargo audit
--deny warnings before releases; real service/browser/provider/fault tests apply
to the feature being claimed. Keep security docs, limitations, CHANGELOG and
release notes with each pass. Each development version is a tested local
commit. The maintainer can assess multiple checkpoints together. Actual
releases and tags require exact-source assessment and tested remediation.
RETEST REQUIRED never qualifies as PASS.
The maintainer performs that pentest. Completed candidate work may be committed
locally for their retest; a commit does not attest acceptance. The maintainer
pushes unless they explicitly delegate it. GitHub failures follow the
fix/report/retest loop in the runbook.

See [release runbook](docs/RELEASE_RUNBOOK.md), [threat model](docs/threat-model.md)
and [controls](docs/security-controls.md). GitHub uses CodeQL **Default setup**;
no advanced scanning workflow is added. Settings must be enabled externally.

Production runtime processes must never hold bootstrap root tokens or OpenBao
recovery shares. Secrets do not belong in URLs, logs, arguments, payload caches
or search indexes. Login-session tmpfs custody shortcuts are only test fixtures
and have no production support claim.

All project-operated initialization, runtime, build and release secrets must
come through OpenBao; public Rust setup/build needs none. Vault startup trust
and independent recovery custody are the minimal explicit bootstrap boundary.
The released v0.2 fixture issues service passwords in OpenBao before consumer startup;
v0.8.0 qualifies private tmpfs delivery. Production identity activation and production custody remain
separate qualification passes. Legacy v0.1 fixture data is preserved unchanged. See [secret lifecycle](docs/SECRETS_POLICY.md).
Search is optional infrastructure; current database permissions govern hits
and aggregates in both backends. See [search design](docs/SEARCH_DESIGN.md).

Apply the additive [verification gates](docs/VERIFICATION_GATES.md) and
[versioned gap owners](docs/gap-reconciliation-2026-10-03.md). The v0.3.0 [workflow policy](docs/WORKFLOW_POLICY.md) addresses reference-admission
bypasses. The v0.4 [Cargo policy](docs/CARGO_POLICY.md) adds compiler-backed portable admission.
Fixture ownership and source/report metadata
validation retain confirmed enforcement limits with later owners;
the [v0.10.0 evidence contract](docs/RELEASE_EVIDENCE.md) binds reviewed metadata to Git source and exact inventories. Assessor and distributed-artifact authentication require independent trust.
Public untrusted-job endpoints remain disabled until authority, admission,
kernel isolation, fencing, egress, TLS and recovery qualify together.
