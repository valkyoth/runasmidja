# Application messages v1

The Rust facade exposes `runasmidja::api` for metadata and
`runasmidja::application` for local commands. The
[examples](examples-v1.json) are JSON representations of those values.
The top-level example file groups independent cases for tests. It is
not an endpoint body. HTTP routes and their first OpenAPI subset belong
to v0.29.0. No server accepts a recipe today.

## Local use

```rust
use runasmidja::api::Problem;
use runasmidja::application::{EngineClient, LocalApproval, LocalEngine, hex_request};

fn example() -> Result<[u8; 5], Problem> {
    let request = hex_request(1, 1)?;
    LocalEngine.validate(request.recipe)?;
    let _plan = LocalEngine.explain(request.recipe)?;

    // In a UI, wait for the user to choose Run here.
    let approval = LocalApproval::approve(request, b"48656c6c6f");
    let mut output = [0; 5];
    let receipt = LocalEngine.run(request, Some(approval), &mut output)?;
    assert_eq!(receipt.counts.produced, 5);
    Ok(output)
}
```

An independent [client](../../tests/clients/lib.rs) uses only the facade.
Run `python3 scripts/check_client.py` with Python 3, Rust, the two
[portable targets](../../README.md#contributor-checks) and Node 22+.
It compiles outside the workspace for native, Thumb and Wasm, runs natively
and checks public examples in JavaScript. [Browser tests](../releases/v0.14.0-scope.md#reproduce-w14)
exercise the worker separately.

## Closed envelopes

All fields in each object are required exactly once. Preserve duplicates
until validation. Drop no unknown field silently. Raw JSON limits, parser
selection, transport errors and HTTP authorization remain adapter work.

| Shape | Fields and constraints |
| --- | --- |
| Recipe | `schema` = integer 1, `operation` = dotted lowercase ASCII name up to 64 bytes, `revision` = nonzero u32. Only `hex.decode` revision 1 is installed |
| Artifact reference | `schema` = integer 1, `artifact` = 1–64 ASCII letters, digits, underscores or hyphens, `generation` = nonzero u32, `offset` and `length` = unsigned canonical decimal strings |
| Local request | Session-local nonzero u32 run ID, workspace generation and recipe. Input bytes and authority are separate |
| Local receipt | The same run ID and generation with consumed and produced byte counts. A host rejects a stale generation |
| Problem | Stable `code` from the [error catalogue](../../crates/runasmidja-api-model/src/error.rs), plus a decimal-string `offset` for an offending byte. No input, key name, stack trace or provider message |

Offsets count bytes from zero. `"0"` is the only zero spelling. No signs,
padding, whitespace, exponent or fractional part. Each value and the
exclusive end must fit u64. JavaScript consumers should compare with
`BigInt` and serialize the original strings. Numbers at the boundary can
lose precision. See [RFC 8259 section 6](https://www.rfc-editor.org/rfc/rfc8259#section-6).
Reference parsing confers no rights to read an artifact.

## Approval and capabilities

Validation and explanation inspect the selected operation and revision.
They do not parse payloads, approve execution, retrieve keys or publish
output. A local host supplies approval only after a deliberate action.
The private grant binds an immutable slice, operation, revision, run and
generation. Moving consumes it. A trusted host can always create another
one. It is a programming boundary, not a credential for a remote server.

The local profile uses one step, no upload and no automatic save.
The [seed limits](../releases/v0.13.0-scope.md) still apply. The actual
maximum decoded length is 16 KiB. An input over 32 KiB is rejected.
A malformed digit or missing partner returns the exact source position.
Run rejection leaves the destination unmodified.

Suite, parameter, purpose, key and policy identifiers reserve separate
nonzero u32 slots and nonzero revisions. A slot never enables a suite or
confers trust. No raw key, SDK or provider object occurs in these messages.
