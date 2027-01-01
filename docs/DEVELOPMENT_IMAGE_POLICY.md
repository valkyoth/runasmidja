# Development image updates and accepted risk

The maintainer approved this policy on 2026-12-04 and requested the refreshed base review on 2026-12-05 for private, synthetic,
disposable Runasmidja fixtures. It does not authorize production deployment,
clean-scan claims, public image distribution or removal of scanner findings.

The current fixture uses PostgreSQL 19.0 source on Wolfi, the upstream OpenBao
2.7.4 static binary on Wolfi and the signed Chainguard Valkey 9.2.2 image.
PostgreSQL and OpenBao caches have separate v0101 directories. The v0.8 fixture keeps session custody on private tmpfs.
PostgreSQL beta/RC ready markers are explicitly rejected without altering data.
This fresh GA qualification is not a beta-to-GA migration claim.

## 2027-01-01 refresh

The refreshed signed index selects Linux/amd64 Wolfi leaf
`sha256:2f447fe747b4c5baaed018bf013a85d0058e488d07f29b8d198dbfa3ec97439c`.
The [new upstream](https://github.com/openbao/openbao/releases/tag/v2.7.4)
executable is bound by the [image lock](../deploy/podman/openbao/image.lock.json)
and the [development policy](../deploy/podman/openbao-development-risk.json).
The approval date records the existing policy. A pin update is not a new
maintainer assessment. The previous recipe and review remain at v0.10.0.

The [new runtime inventory](../sbom/images/openbao.cdx.json) contains
go-jose v4.1.9 and v3.0.5. Its retained HIGH
[CVE-2026-116587](https://github.com/advisories/GHSA-mgcc-cww5-fp2q)
affects the v3 component. The strict gate still rejects OpenBao. Only the
synthetic development profile can proceed. Keep production blocked, monitor
upstream, and repeat signature, binary, inventory, startup and recovery checks
after any replacement. A clean v4 component cannot clear a finding in v3.

## OpenBao boundary

The signed upstream image and signed Wolfi base must pass provenance checks.
Only the hash-verified static upstream executable is copied. The upstream rootfs
scan is retained as extraction-only diagnostics; vulnerable Alpine packages are
not copied or accepted for runtime. The actual Wolfi archive is independently
scanned and its config/layers/hash checked before receipt publication.

`deploy/podman/openbao-development-risk.json` binds the upstream leaf, binary
SHA256 and Wolfi leaf. Its status is `accepted-risk-not-clean`. Only affected
components identified as Go libraries from the pinned upstream binary qualify.
All findings stay in the SBOM. OS-package findings, mixed/ambiguous components,
scanner failures, malformed evidence and provenance failures still reject.
Acceptance of this risk provides no evidence of non-exploitability.

Build explicitly with `python3 scripts/build_openbao_image.py --development`.
The fixture selector uses this profile; development admission applies to the validated local OpenBao image across private
fixture instance names. The gate runs at admission and never stops running services. A strict builder cannot
reuse a development receipt. Strict `python3 scripts/image_gate.py` still rejects
this affected image. Changing an upstream/base/binary pin requires renewed policy
review; new bundled findings for the approved binary remain visible under this
approval. Investigate reachable vulnerabilities and active exploitation; review
all remaining risk and deployment controls before any production admission.

The official upstream OpenBao rootfs currently has blocking OS advisories.
Runtime switching to it is unavailable; historical same-version rollback results
must not be treated as qualification of these new pins. Expired v0.2.3 UNKNOWN
not-affected reviews remain historical and do not authorize current execution.

## Reuse provenance and limits

Reviewed Pawalyze commit `4c682d59d7d3d54e17638485363971ed917d9301` locally.
Adapted its PostgreSQL 19.0 entrypoint, OpenBao development-risk classifier,
builder and regression patterns, replacing project-specific names and integrating
Runasmidja's existing archive, provenance and evidence custody. The source project
and Runasmidja orchestration use EUPL-1.2; upstream PostgreSQL, OpenBao and Wolfi
packages retain their own licenses. No sibling directory is needed at runtime.
The current reviewed Wolfi base is newer than the reference recipe's base.

Moving a binary to Wolfi removes the old OS packages, not its bundled libraries.
These are trusted-host local builds, not bit-for-bit reproducible or publisher-
signed distributions. Keep notices and full redistribution qualification as a
separate release gate. Fluxheim's official Wolfi image and optional Meilisearch
retain their planned admission passes; no untested image is introduced here.
