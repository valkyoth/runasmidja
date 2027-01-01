# PostgreSQL 19.0 on Wolfi

This is a disposable Linux/amd64 test image built by Runasmidja, not a
Chainguard/OpenSerbia/PostgreSQL-maintained distribution or production claim.
The maintainer authorized the source-build approach on 2026-10-03.

The official [PostgreSQL tarball and checksum](https://www.postgresql.org/ftp/source/v19.0/)
are pinned in source.lock.json. The Wolfi base is an immutable platform leaf
authorized by its signed index and exact reviewed Chainguard workflow/issuer.
APK verifies repository/package signatures using the base image's bundled keys;
current repository packages are resolved during each rebuild. Builds are not
claimed bit-for-bit reproducible; their final dependency inventories are retained.

The example [postgres-wolfi](https://github.com/openserbia/postgres-wolfi/) at
3f87615e52a712d65e66aea1e49ef7a3d86db808 was reviewed as a design reference.
Its recipe/entrypoint are not copied. Its PostgreSQL 16–18 package approach does
not supply 19.0. Our separate compiler stage builds the official source
and bundled contrib extensions; the runtime has neither compiler, Perl nor gosu.

Only the current fixture is supported: fixed database `runasmidja`, peer local
authentication, SCRAM host authentication, a validated 64-byte lowercase-hex
password file and fixed PGDATA. Password envs, root, symlinks, partial/legacy
data and other database/auth settings are rejected. Initialization runs a
socket-only temporary server, then starts the final server after setup completes.
The image runs UID/GID 999 with a read-only root, no capabilities and mapped
rootless host ownership. The database volume remains writable; socket/temp
directories are bounded namespace-private sticky tmpfs mounts.
The fixed [authentication file](fixture-hba.conf) is copied into the read-only
image and selected with PostgreSQL's [startup setting](https://www.postgresql.org/docs/19/runtime-config-file-locations.html).
Only local peer access as postgres and SCRAM logins to runasmidja as the two
fixture roles are allowed. The client checks the selected path, verifier
setting and ordered [file rules](https://www.postgresql.org/docs/19/view-pg-hba-file-rules.html).
Those rules describe file contents. Separate positive and incorrect-password
tests exercise the running server for both roles. Retained control records must
be regular files of the exact size with one line ending.

`qualification_postgres.py` verifies authentication policy, UTF8/C.UTF-8,
runtime package absence and 20 fail-closed startup profiles. Full stack qualification calls it too.
ICU/readline and unqualified optional integrations are outside this profile.

Use `python3 scripts/build_postgres_image.py` to build/scan, or ordinary
`stack.py up` to build a missing image and validate it. The image gate requires
the current recipe fingerprint, local owner-only receipt, immutable image ID,
archive/config/layer SHA-256 binding and a current scan before execution.
Public-source builds need no signing secret. Each builder holds the exclusive
cache lock through publication. Readers hold the shared lock through archive
validation and scanning. Keep the `artifact.lock` inode in place. Local receipts
trust the host user; they are not cryptographically authenticated release
provenance. Production signing/build identity retains its later owner.

Builds require Linux cgroup v2 with delegated CPU/memory/PID controllers and a
systemd user manager supporting DelegateSubgroup (systemd 254+). Unsupported
limits fail closed. The owned build unit has a 2-CPU quota, 5 GiB memory ceiling,
zero swap and 512 tasks. Each build step additionally has 2 GiB memory/no extra
swap and nproc=512. Actual kernel limits are checked, not inferred from flags.
Rootless Podman uses an independent VFS store/run/temp tree on private 3 GiB
tmpfs in a private mount namespace, with an empty registry auth file. The local
engine is selected explicitly even when a remote Podman endpoint is configured.
The fixture does not modify OS packages or the ordinary container store while
compiling. The owned cgroup is stopped on completion/failure; it contains build
descendants without relying on a recycled process-group ID.

Archive stdout is streamed through a 512 MiB byte counter before disk writes;
stderr is capped at 1 MiB. A 0600 exclusive no-follow temporary file is synced,
then atomically renamed and its parent synced. Producer/flood/deadline failures
preserve the old archive and reap the producer. Old and in-progress archives
can each occupy at most 512 MiB. The committed archive, retained candidate and
in-progress replacement can coexist (at most 1,536 MiB total). A leftover temporary file blocks retry rather
than being silently trusted. Config/layer validation and a strict image scan
precede import into the ordinary Podman store. Source is capped at 30 MB;
build output at 1 MiB, steps at 1,500 seconds and the whole unit at 1,800 seconds.
Private logs/receipt/archive are local-only; public SBOM identities never contain
workstation paths. Run `python3 scripts/build_sandbox.py --qualify` for real
kernel-limit checks, a bounded build step and tmpfs ENOSPC evidence.

The builder exports `candidate.tar`, validates its recipe/config/layers/hash,
scans it without requiring a final receipt, imports it and verifies the loaded
image ID. Only then does publication replace `image.tar` and write `receipt.json`
last. Scanner/import failures leave any previous committed archive and receipt
intact. Publication first removes the old receipt, so an interruption between
archive replacement and final receipt leaves `ensure_image()` free to rebuild
on retry. A visible valid receipt after a directory-sync error is resynced and
validated on retry. No image is admitted from partial scanner output: every
nonzero scanner exit fails, while completed reports determine vulnerability policy.

Weekly freshness checks detect upstream PostgreSQL releases/checksum drift and
new Wolfi base indexes. Review/update pins, rebuild, rescan and requalify before
admission. A new image ID cannot silently replace an existing container.
The old official PostgreSQL pin and data stay retained, with no CVE waiver.
The application component is recorded with its source hash in the runtime SBOM;
Trivy's OS scan does not automatically analyze advisories for compiled C source.
PostgreSQL upstream security/release review remains a separate requirement.
The [security information](https://www.postgresql.org/support/security/) and
[PostgreSQL 19 release notes](https://www.postgresql.org/docs/19/release-19.html)
were reviewed on 2027-01-01. This uses GA source in a fresh volume; retained
beta/RC volumes are rejected and never upgraded in place. Real data migration
and production qualification retain their separate roadmap owners.
The GA entrypoint is adapted from Pawalyze; see [reuse provenance](../../../docs/DEVELOPMENT_IMAGE_POLICY.md).

The recipe/entrypoint are EUPL-1.2. PostgreSQL remains under its
[PostgreSQL License](https://www.postgresql.org/about/licence/), not EUPL;
Wolfi packages retain their individual SBOM licenses/source notices. Public image
redistribution needs the complete corresponding notices/source obligations and
separate publishing authorization. This task publishes no image or tag.

## v0.6.0 qualification

The stack smoke check uses the scoped OpenBao credentials and a separate TCP
session for each login. Its runtime-role test checks both row counts around a
rollback in the same session. Its catalog denial requests zero rows and requires
the server's insufficient-privilege SQLSTATE. The qualification command also
checks Podman's effective published ports and the existing initialization
denials. See the [v0.6.0 release notes](../../../release-notes/v0.6.0.md).
