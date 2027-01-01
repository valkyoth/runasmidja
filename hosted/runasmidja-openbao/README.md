# Private OpenBao adapter

This Linux host crate lives in a separate Cargo workspace. Running the local
CLI, serving the browser client and compiling a portable consumer require no
vault and no registry downloads. This crate has no public HTTP route.

For purpose-bound reads and their test commands, see the
[secret reference contract](../../docs/SECRET_REFERENCES.md).

## Contract at v0.17.0

A trusted supervisor selects the loopback port and supplies the expected
certificate and one scoped grant. The child expects one big-endian u16
length followed by the DER trust anchor (1–8192 bytes), then a second u16
length followed by a visible ASCII token (1–4096 bytes) and EOF. It consumes
the grant once. Only the public port is an argument. The supervisor closes
stdin and enforces a ten-second subprocess limit. No shell is involved.

The SDK uses one private root, a numeric loopback address, TLS 1.3, a two
second connect timeout, four seconds per request, 4 KiB request and 16 KiB
response body limits. It disables redirects. The supervisor supplies an
empty environment. The adapter rejects standard HTTP proxy variables and
TLS key logging because ambient proxy selection otherwise affects the SDK.
The probe must establish the exact 2.7.4 profile without a token before
attaching it to a typed self-revocation request. No fallback or automatic
version range. Recheck the version with a new connection for every grant.
Only this single-node fixture is qualified.

The child emits no output. Exit 0 means success, 2 invalid configuration,
3 incompatible profile, 4 authenticated endpoint returned HTTP 403 and
5 unavailable or unclassified failure. A timeout, abnormal exit, unexpected
output or failed compatibility check is never evidence of a denial.
The parent validates role policy and lifetime, checks denial on reuse and
attempts cleanup even on error. Root and recovery credentials stay with
the bootstrap owner. A token alone cannot prove its scope to the child.

SecretBytes clears the handoff scratch array on drop. The SDK SecretString
owns the copied token. Python, pipes, buffered stdin, TLS, allocator, kernel
and process termination can retain copies. There is no guaranteed erasure.
The private vault has an [accepted upstream risk](../../docs/DEVELOPMENT_IMAGE_POLICY.md).
Do not use this test path for production credentials.

## Reproduce

From the repository root, install the pinned Rust toolchain, then run

```sh
cargo fetch --locked --manifest-path hosted/Cargo.toml
scripts/check_hosted.sh
scripts/check_hosted_supply.sh
```

For the optional real service exercise, follow the
[fixture prerequisites](../../docs/local-stack.md) and stop any other stack
using the same ports. Use Bash to stop the disposable services on exit.

```sh
(
  set -eu
  export RUNASMIDJA_STACK_ID=v017-sdk
  trap 'python3 scripts/stack.py stop' EXIT
  python3 scripts/stack.py up
  python3 scripts/qualify_sdk.py
)
```

The TLS fault server uses a separate test identity and a synthetic marker.
It records the request sequence, verifies the token-free health request,
rejects changed profiles, oversized replies and redirects, and exercises
redaction of an HTTP 403 response. Real service evidence requires the
actual OpenBao run too. Older fixtures retain their own certificates.
The Rust adapter requires a server leaf. Create a fresh disposable instance
instead of replacing old trust material in place.
