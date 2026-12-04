# v0.4.0 developer verification — 2026-12-04

Candidate evidence, not maintainer pentest acceptance. Baseline is signed v0.3.0.
All commands ran locally; no containers/build/scans were added to GitHub CI.

| Check | Result and boundary |
| --- | --- |
| `scripts/checks.sh` | PASS: format, Clippy, Rust debug/release/all-features, rustdoc, repository policy and 283 Python regressions |
| Portable consumers | PASS: five libraries individually and jointly, native/thumbv7em-none-eabihf/Wasm, none/default/all features; 54 consumer checks |
| Compiler regressions | PASS: 11 fixture tests including std/alloc/default/unified leaks, public host-type leakage and inherited unsafe-forbid |
| Optimized Python suite | PASS: all 283 tests under PYTHONOPTIMIZE=2 |
| `cargo deny check` | PASS: advisory, source, license and bans |
| `cargo audit --deny warnings` | PASS: 1,597 current advisories; six local packages, no vulnerable dependencies |
| `scripts/check_freshness.py` | PASS: all monitored official Rust/crate/tool/action/service/checksum/base pins current |
| `scripts/check_github_policy.py` | PASS: live SHA-pinning setting remains enabled |
| Native and scratch probe | PASS: actual health/rejected routes; scratch nonroot/read-only constraints |
| `scripts/qualify_probe_wolfi.py` | PASS: current signed base, archive/executable identity, health/denials and limits; no blocking scan findings |
| PostgreSQL build | PASS: pinned 19.0 source, signed base, bounded build, exact archive scan/import/receipt; no blocking scan findings |
| OpenBao development build | PASS under explicit acceptance: signed inputs, hash-verified binary, archive/receipt; CVE-2026-116587 retained as HIGH affected risk |
| `scripts/stack_qualification.py` | PASS against fresh v040-current: issuance, interrupted retry, sealed/bad-CA/identity denials, root revocation, restart, persistence and disclosure checks |
| OpenBao runtime | PASS: 2.7.3 binary/base, TLS, scoped KV/AppRole, audit ENOSPC denial and recovery |
| PostgreSQL runtime | PASS: 19.0, transaction/role controls, UTF8/C.UTF-8, no compiler/Perl/gosu, 14 invalid startup profiles including beta/RC markers |
| Valkey runtime | PASS: 9.2.1, ACL/auth/key/command denials, actual eviction, restart/nonpersistence, kernel limits |
| `scripts/qualification_bounds.py` | PASS: actual audit tmpfs ENOSPC, log rotation and bounded capture on refreshed base |
| Public inventories | Identity-checked copies from immutable private scan snapshots; privacy/schema/repository checks PASS |
| `git diff --check` | PASS |
| `scripts/check_release.py 0.4.0` | Expected refusal: maintainer assessment is NOT RUN |

Pawalyze reuse, exact approved risk scope and current official OpenBao runtime
rollback blockage are documented in [development image policy](DEVELOPMENT_IMAGE_POLICY.md).
The current PostgreSQL release/security notes were reviewed separately because
an OS scanner does not automatically cover source-built PostgreSQL C code.

The native runtime remains only a serial development health probe. No browser,
recipe, production API, actual cache expiry, production vault custody, durable
audit, database migration or exhaustive feature/provider contract proof is claimed.
Older fixture data is retained. The new synthetic fixture does not migrate it.
The [assessment](../security/pentest/v0.4.0.md) must remain NOT RUN until the
maintainer evaluates the exact committed candidate. Release readiness is read-only;
all six manifests have publish=false. No push, tag or crate publish was performed.
