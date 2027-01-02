# Credential rotation exercise

v0.19.0 qualifies one transition for a **synthetic read-only registry
credential**. It runs only in an explicitly named disposable vault with
one cooperating supervisor holding the existing fixture lock. The service
and Cargo grants from [v0.18](SECRET_REFERENCES.md) keep their original
versions. Ordinary users do not need this exercise.

## How to run

Prepare the [private stack](local-stack.md) and stop other test instances
that use the same ports. From the repository root in Bash run

```sh
cargo fetch --manifest-path hosted/Cargo.toml --locked
scripts/check_hosted.sh
(
  set -eu
  export RUNASMIDJA_STACK_ID=v019-rotation-000000000001
  trap 'python3 scripts/stack.py stop' EXIT
  python3 scripts/stack.py up
  python3 scripts/qualify_rotation.py
  python3 scripts/qualify_rotation.py
)
```

Use a new 12-character lowercase hexadecimal suffix for another first run.
The second invocation must report resumed state. Keep the instance ID to
retry an interruption. Do not edit the epoch marker or reset stored data.

## Authority and versions

The existing bootstrap installs only these additional roles in the rotation
profile, then revokes root. OpenBao supplies the random credentials. The
supervisor's dedicated management identity may generate single-use login
material for the two test readers, stage and restore the second slot, advance
the control record and soft-delete the first slot. Its token lasts at most
15 seconds. It cannot change policies, destroy keys or read the application
passwords. The supervisor is trusted. Its test authority can interrupt
service. A compromised coordinator is outside this profile.

Each reader can read only its own slot and the current epoch, renew its own
token and revoke it. An AppRole SecretID lasts up to 30 seconds for one
login. A new login requires a fresh SecretID. Initial tokens last four
seconds, with an explicit 15-second maximum. The supervisor tests one
[renewal](https://openbao.org/docs/commands/token/renew/) for up to ten
seconds and verifies the returned token, policy, lifetime and renewability.
Another reader expires without renewal. The same grant must fail after
revocation, including renewal attempts.

The portable `KeyPolicy` separates use of the current credential from a
deliberate prior-version recovery read. Both versions must meet the trusted
minimum. Enabling recovery when the active version equals that minimum
rejects the policy. Each logical version has a distinct
ACL and one immutable KV revision. The SDK reader checks the active policy
both before and after the pinned KV read. A changed policy prevents the
borrow. An earlier version may be read for the transition check but cannot
authorize new work. The supervisor serializes completion under its lock.
Two reads alone cannot protect a distributed write.

## Restart and recovery

| Session marker | Vault epoch | Allowed action |
| --- | --- | --- |
| 1 | 1 | Prepare and recover the replacement while the first credential is active |
| pending-2 | 1 | Resume the rehearsal and conditional write. No normal delivery |
| pending-2 | 2 | Confirm the staged revision and finish the local marker |
| 2 | 2 | Recheck the active record and finish any remaining verification |
| Other or missing | Any | Stop and preserve custody |

The [KV v2](https://openbao.org/docs/secrets/kv/kv-v2/) control record must
match its own backend revision. The supervisor first soft-deletes the inactive
candidate, observes the failed read, restores it and compares the bytes.
It then persists the pending marker and advances the policy with a
compare-and-set write. A stale write must fail. The new floor rules out
a vault-only downgrade. Missing, destroyed or malformed active data never
selects a previous credential. Replaying both the vault and trusted marker
is outside this single-host model.

The exercise checks an actual stop, sealed restart, unseal, fresh delivery
and audit sink exhaustion. After a successful restart witness the old slot
is soft-deleted. The test never destroys key material. The recovery drill
demonstrates in-vault undelete and restart. Production backup restoration,
external provider changes, automatic database/cache rotation, serializing
multiple hosts and independent anti-rollback custody still need their own
qualification. The existing [image risk](DEVELOPMENT_IMAGE_POLICY.md)
remains a production blocker.
