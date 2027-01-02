# OpenBao on Wolfi — v0.10.1 development profile

OpenBao 2.7.4, Linux/amd64, local COPY-only packaging. The
[official image](https://openbao.org/docs/install/) supplies its reviewed static
executable. The [Chainguard catalogue](https://images.chainguard.dev/directory/image/openbao/overview)
requires organization access; the public registry denied access on 2026-10-04.
We do not introduce paid registry access or own a Go source build. Commercial
Chainguard OS is not assumed to be a public Wolfi starter.

`image.lock.json` binds the exact upstream signed index/platform leaf and signed
Wolfi base, publisher workflow identities/OIDC issuers, version and executable
SHA256. The freshness gate rejects disagreement with global monitored pins.
Material extraction uses a never-started, uniquely owned container; cleanup checks
its captured ID, label and actual image. Hash/ELF checks require x86_64 static
ELF64, without dynamic interpreter/linker headers. The assembled executable is
checked again before admission, and qualification checks the running image.

```sh
python3 scripts/build_openbao_image.py --development
python3 scripts/stack_qualification.py
```

The whitelist includes only the executable, Containerfile and upstream MPL-2.0
[license](OPENBAO-LICENSE). No network, RUN step, vault credentials, Go compiler
or plugin build is involved. The image uses UID/GID 65532; the fixture applies
its existing rootless keep-id mapping. Wolfi base shell/shared libraries remain
inventoried: audit qualification needs shell utilities. This is not shell-free.
The scanner inventories Go module versions but does not supply their complete
license/notice inventory. OS package license identifiers are retained where
reported; the upstream OpenBao MPL-2.0 license is copied explicitly. Complete
third-party redistribution notices must be qualified before distributing this
image. Project orchestration is EUPL-1.2 and does not relicense the executable.

Both inputs pass provenance. The source rootfs scan is retained as extraction-only
diagnostics: only its hash-verified executable is copied. The Wolfi base must pass
strict vulnerability admission. The assembled binary retains its Go findings
under the [development policy](../../../docs/DEVELOPMENT_IMAGE_POLICY.md). The
bounded exported candidate archive must bind image config/layers, then pass
exact-image scans and post-scan fingerprint/archive validation before its private
receipt is published. Failed publication cannot authorize an unreviewed image;
a missing receipt rebuilds, a mismatched existing receipt fails closed. Rebuild
explicitly after reviewed input changes. The timestamp stabilizes metadata only;
this is trusted local custody, not bit-for-bit reproducibility or a publisher
signature on the resulting image. No registry push is performed.

Exact image/archive identities are bound by the private receipt and exported
[public inventories](../../../sbom/images/README.md). Every startup rescans.
The current bundled go-jose HIGH advisory remains affected, accepted only for
synthetic disposable development. The expired v0.2.3 not-affected review is historical.
Strict builds/admission still reject this image. Official upstream rootfs OS
findings block runtime admission, so same-version official rollback is currently
unavailable. No storage migration or production recovery is claimed.
KV v2, AppRole, HTTPS and PebbleDB are exercised; external plugins, HA, mlock,
durable audit and production filesystem hardening remain unqualified.


## Concurrent cache custody

The v0.25.0 review extended the cache fingerprint to cover `custody.py`,
`postgres_image.py` and `image_gate.py`. If you have an older receipt,
rebuild the optional development image with
`python3 scripts/build_openbao_image.py --development` before reuse.

All direct and automatic builders take one exclusive filesystem lock in
`.local/openbao-wolfi-v0101/artifact.lock` before touching context, candidate, archive
or receipt files. It is independent of stack ID. Receipt validation/selection
uses shared access, retained for the complete archive scan. Automatic callers
release shared access before requesting a build; the exclusive builder rechecks
whether another caller already published a valid artifact. There is no lock
upgrade or nested exclusive acquisition.

The directory and persistent lock must belong to the current user with no group/
other access. Symlink/nonregular lock files and multiply-linked locks are denied;
directory-relative opening and close-on-exec prevent accidental path/inheritance
misuse. Never remove/replace the lock to unblock a waiter. A terminated owner
releases its kernel lock automatically; an incomplete publication is rebuilt
under exclusive access. A normal failure releases the lock without authorizing
an unreviewed artifact. This serializes cooperating local tooling, not malicious
code with the same user's filesystem authority. Other artifact caches retain
their separate existing contracts.


Scan evidence now uses per-service transactions and immutable image/content-keyed
snapshots. Use the [exact-snapshot export procedure](../../../docs/IMAGE_EVIDENCE.md);
old fixed-name local reports are historical and are not updated or accepted
for current export. Probe annotations and qualification records use the same
publication contract.
