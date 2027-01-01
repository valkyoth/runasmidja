# Project secret references

The application port is `runasmidja::ports::secrets`. It has no SDK, paths,
host clocks, allocation or transport types. A local workbench user needs
none of this setup. No reference is an API credential, URL parameter, help
example, cache key, model input, diagnostic label, search field or saved
user recipe argument. No user operation key is persisted. Keep the
[API](WEB_API.md) separate from the trusted process that grants access.

## What v0.18.0 does

1. A supervisor authenticates directly to the private TLS vault and checks
   exact AppRole policy, no inherited identity policies and a bounded TTL.
   It starts timing *before* login. The private fixture admits one workspace.
   An independently approved purpose determines which field may be delivered.
2. A `SecretRef` names a nonzero workspace, a protocol-specific purpose
   and a nonzero key version. It carries no authority. The delivery lease
   is single-use, capped at ten seconds and shortened to fit the grant.
   The supervisor times the whole child. The adapter rechecks elapsed time
   before networking, before reading KV and before entering the consumer.
3. The [adapter](../hosted/runasmidja-openbao/README.md) checks the exact
   TLS profile, then performs one explicit [KV v2](https://openbao.org/docs/secrets/kv/kv-v2/)
   read of version 1. There is no latest-version lookup or fallback. It
   requires the requested version, nonempty creation time, no deletion or
   destruction, the expected fields, and 64 lowercase hex characters per
   value. The SDK treats omitted deletion flags as clear. This contract
   trusts the verified service for accurate status and grant enforcement.
4. Only the matching bytes reach one synchronous consumer. A receipt records
   the reference and the remaining delivery window at callback entry.
   The receipt cannot renew access. Failures are indistinguishable to the
   portable caller. Never convert a refusal into an anonymous connection.
   The supervisor revokes the grant, including after a child failure.

The test runtime role reads both the database and cache fields together.
Field selection protects the consumer, while a compromised adapter could
see both. Build registry access uses a separate role. The callback cannot
retain the borrow but trusted code could copy it. Service revocation blocks
future reads and cannot erase an already issued value. No secure-erasure,
production tenancy or live GitHub authentication claim follows.

## Holder inventory

| Owner and purpose | Authority and version | Current boundary |
| --- | --- | --- |
| Bootstrap supervisor | Private server TLS identity, external custody and recovery, initial root | Login-session custody. Root revoked before SDK tests. No root or unseal handoff |
| PostgreSQL provisioner | Provision identity, admin and application passwords at KV v1 within KV v2 | Separate bootstrap path. No migration or administrator reference in the port |
| Database and cache clients | Runtime grant up to 900 seconds, version 1, SCRAM-SHA-256 or Valkey ACL | Two approved references, distinct values. Receipt covers a single delivery |
| Private dependency reader | Read-only registry grant up to 15 seconds, version 1 | Third reference, synthetic Cargo registry only. Public Cargo needs no credential |
| Publishing, signing and deployment | Short-lived independent [workload grants](releases/v0.9.0-scope.md) | Existing isolated exercise only. Transit signs without exporting the key. No SDK signing or real publishing grant |
| Sessions, storage encryption, authentication and service TLS | Separate roles, suite, key purpose, version and policy epoch required | Unavailable. Follow the [migration policy](POST_QUANTUM.md) before introducing an algorithm |
| Search and external integrations | Distinct initial provisioning, runtime read/write and connector identities | Unavailable. No master key or raw secret in the Web API, browser, model, search or analytics |

## Reproduce

Use the [maintainer prerequisites](local-stack.md) and stop other test
instances on the same ports. From the repository root in Bash run

```sh
cargo fetch --locked --manifest-path hosted/Cargo.toml
scripts/check_hosted.sh
(
  set -eu
  export RUNASMIDJA_STACK_ID=v0101-qualified-001800000001
  trap 'python3 scripts/stack.py stop' EXIT
  python3 scripts/stack.py up
  python3 scripts/qualify_secret_refs.py
)
```

The exercise uses only synthetic credentials. The example child receives
a 78-byte private prefix containing approved and requested purposes, scope,
version, remaining milliseconds and an independent 64-byte witness followed
by the normal SDK handoff. The extra witness copy exists only for this
local comparison. A wrong witness must fail. No credential appears in
arguments, environment, stdout or stderr. A TLS test peer records exact
request paths with synthetic markers. A real grant is revoked and another
is allowed to expire. See the separate [v0.19.0 rotation exercise](SECRET_ROTATION.md) for
reacquisition, promotion and restart.
