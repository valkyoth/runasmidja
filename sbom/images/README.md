# Fixture image inventories

These CycloneDX reports cover the exact Linux/amd64 runtime images selected by
[images.json](../../deploy/podman/images.json) after fixture profile selection,
plus their Wolfi build base. They
supplement the separate Cargo-only inventory. The local PostgreSQL marker and selected Wolfi OpenBao profile
resolve to immutable image IDs bound by their private build receipts.

Current images scanned on 2027-01-01 using reviewed Trivy 0.77.0, with
UNKNOWN/HIGH/CRITICAL severity, unfixed findings included, fresh advisory data
and no ignore/VEX policy. Each committed current report is an identity-checked
copy of an immutable local snapshot. Historical rollback files retain their
original dates and do not authorize execution with current pins.

| Image | Components | Findings | Disposition |
| --- | ---: | --- | --- |
| Fluxheim v1.8.3 proxy-wolfi | 26 | 0 blocking in scanner inventory | Development smoke only. [Rust dependencies and limitations](../../deploy/podman/fluxheim/README.md) |
| Wolfi OpenBao 2.7.4 | 319 | 1 HIGH (CVE-2026-116587) | Accepted risk for synthetic development only; not clean |
| Wolfi/PostgreSQL 19.0 | 29 | 0 blocking | Verified source/base and local archive binding |
| Wolfi Valkey 9.2.2 | 25 | 0 blocking | Signed index binds platform leaf |
| Wolfi base | 25 | 0 blocking | Signed index binds platform leaf |
| Wolfi probe base | 3 | 0 blocking | Signed index binds platform leaf |
| Wolfi Runasmidja probe | 4 | 0 blocking | Local archive/executable binding and actual probe qualification |

Old official OpenBao/Valkey and blocked PostgreSQL reports are historical. The
current upstream OpenBao source-rootfs diagnostic is retained privately; it has
OS findings and is not admitted for runtime. Only its hash-verified static binary
is copied to the independently scanned Wolfi image. See
[development risk approval](../../docs/DEVELOPMENT_IMAGE_POLICY.md).

The local PostgreSQL image ID is
`sha256:d273cf8ad0060050241e1c96de93463f4b8606aa364d415f7ada88fdeef76ad4`.
The local OpenBao image ID is
`sha256:0ada9caef3a6eb5b7bcaf7fde79eee2365f6c1199c12c0636b09c6de2063a808`.
Private receipts bind source recipes and archive hashes. These are trusted-host
local builds, not bit-for-bit reproducible or publisher-signed distributions.

The PostgreSQL application is explicitly recorded with the official source hash
and license; Trivy inventories the runtime OS libraries but does not automatically
analyze advisories for compiled PostgreSQL C source. Official upstream security
and release review remains necessary. A zero scanner result is not a pentest PASS.

The original blocked scan is retained in
[postgres-official-blocked-2026-10-03.cdx.json](postgres-official-blocked-2026-10-03.cdx.json).
No ignore/VEX filter removes findings. The earlier
[GO-2026-5932 review](../../security/advisories/README.md) is historical and expired;
it does not authorize the refreshed OpenBao binary. The original PostgreSQL
provenance exception did not waive its findings.

Run `python3 scripts/install_image_tools.py`, then `python3 scripts/stack.py smoke`
to regenerate development-profile reports. Strict `python3 scripts/image_gate.py`
intentionally rejects accepted-risk OpenBao. Startup always rescans.
Heavy qualification and evidence retention are local, not GitHub CI. Committed
snapshots are evidence for these specific images and scanner database, not future
rebuilds or advisory databases.
Public root component names are stable image identities; generation and
repository checks reject known private home/temp/Windows/network/workspace path
patterns in parsed keys and values; this is not proof that arbitrary text is
nonsensitive. See [privacy scope and resource budgets](../../docs/IMAGE_EVIDENCE.md#known-host-paths-and-public-tree-resource-limits).

## Probe inventories (available since v0.2.1)

`probe-base.cdx.json` records the signed Wolfi static base; `probe.cdx.json`
records the locally assembled exact scanned image and the first-party probe's
executable hash/EUPL-1.2 license. Base package license identifiers are retained
from scanner evidence; see each component's licenses. The scanner does not
recover Rust dependency metadata from our stripped executable: the Cargo SBOM
and advisory audit remain required separate evidence. Qualification runs locally,
not in GitHub container CI. No registry image is published by generating SBOMs.

`valkey.cdx.json` inventories the v0.2.2 signed Wolfi default.
`valkey-official-v0.2.1.cdx.json` preserves the exact rollback image inventory.
The rollback exception does not apply to the new image. See the
[Valkey provenance and operating profile](../../deploy/podman/valkey/README.md).


`openbao.cdx.json` inventories the v0.2.3 locally assembled Wolfi default.
`openbao-official-v0.2.2.cdx.json` preserves the signed upstream/rollback inventory.
Both retain the same UNKNOWN advisory with separate exact-image reviews; the
Wolfi review derives affected-package absence from the byte-identical static
executable, not from a generalized base-image exemption. See the
[OpenBao recipe](../../deploy/podman/openbao/README.md) for binary/recipe/archive
identities and upstream MPL-2.0 license custody. The exact image was tested with
built-in KV/AppRole/PebbleDB; external plugin compatibility is not attested.


Scan evidence now uses per-service transactions and immutable image/content-keyed
snapshots. Use the [exact-snapshot export procedure](../../docs/IMAGE_EVIDENCE.md);
old fixed-name local reports are historical and are not updated or accepted
for current export. Probe annotations and qualification records use the same
publication contract.
