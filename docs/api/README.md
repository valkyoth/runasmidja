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

Unless explicitly optional, each field is required exactly once. Preserve duplicates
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

## Operation descriptors

Use `runasmidja::operation::resolve` for an exact ID and revision. Pass
ordered argument fields to `operation::bind` to check names, types and
defaults before creating a draft. The [closed step schema](operation.schema.json)
uses a separate `arguments` object. Reject duplicate keys before mapping
objects and require integer tokens for integers even if a JSON validator
accepts other numeric spellings. Unknown fields and host capabilities
are denied. See [the catalogue](../OPERATIONS.md). The v1 command above
retains its original three recipe fields.

The [linear client](linear.md) compiles up to 16 typed entries and requires
explicit approval for one run. Its local worker protocol is separate from
this envelope.

## Search

See [public search examples](search-v1.json). Each example is an independent
value. The only running client path is local operation lookup. For example,
`runasmidja::application::search::find_local` takes a checked
`runasmidja::ports::search::Query` and returns the first matching recipe or no
match. There is no search endpoint. Keep local-only queries in the worker.

For saved metadata, `application::search::saved_request` accepts
duplicate-preserving fields. Supply the authenticated actor separately to
`ports::search::SearchService`. A website and external client will use the
same shape regardless of backend.

| Value | v1 rules |
| --- | --- |
| Query | Nonblank 1–128 UTF-8 bytes. Literal substring, ASCII case-insensitive, otherwise exact bytes. No trimming, normalization, wildcards or expressions |
| First request | `schema` integer 1, `query` string, `limit` integer 1–20. No scope, filters, provider settings or authority fields |
| Continuation | Repeat the same request with exactly one additional `cursor` string. Copy the previous `next` unchanged. Use exactly 32 ASCII letters, digits, underscores or hyphens |
| Capabilities | `ranking` and `freshness` are `id` and `current`, or `relevance` and `eventual`. Both use `syntax` = `literal` and `typoTolerance` = false |
| Page | `schema` integer 1, `hits` array up to the requested limit and optional `next` only for an additional visible match. Omit absent handles |
| Hit | `id` and `revision` are nonzero canonical decimal u64 strings, `kind` is `recipe` or `collection`, `title` is an approved current name under the same text bounds. Render as text only |

Both terms and titles reject C0/C1 controls, DEL, U+00AD, U+061C,
U+115F–U+1160, U+180E, U+200B–U+200F, U+2028–U+202E, U+2060–U+206F,
U+3164, U+FEFF, U+FFA0, U+FFF9–U+FFFB and U+E0000–U+E007F. A term or
title containing only whitespace and Braille blanks (U+2800) is empty.
Braille spacing within text is preserved. These checks cover specific
characters and cannot classify sensitive information. The trusted owner must review
the title itself. The [authorization contract](../SEARCH_DESIGN.md) checks
the current classification before every projection.

Search errors carry a single safe code. Fix `malformed`, `unsupported_schema`,
`invalid_query` or `invalid_limit` before retrying. On `restart_search`,
discard the handle and start again. `unsupported_search` indicates an
unavailable configuration. `search_unavailable` withholds the entire result
when the provider or current authority cannot be confirmed. Never echo a
query, token, scope, result total or backend exception in a diagnostic.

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
