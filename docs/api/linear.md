# Local linear recipes

A recipe starts with bytes. Add one to 16 steps from the
[operation catalogue](../OPERATIONS.md). Each step selects the exact
ID, semantic revision and arguments. Omit a choice to use its default.
Required integers use a canonical unsigned value from 0 to 255. Preserve
field multiplicity and reject duplicate and unknown fields. There is no
network endpoint, secret resolution, automatic execution or persistence.

## Work admission

The 32 KiB input cap and 16-step cap apply together with a shared limit
of 131,072 work units. For example, a 4,094-byte input fits 16 XOR steps.
One more byte would require 131,073 units. The compiler checks types and
lengths first, then reports `limit_exceeded` at the first zero-based step
that would cross the work limit. No step runs and no output is published.

| Recipe | Largest input with default windows |
| --- | ---: |
| `text.decode` then `text.encode` | 26,210 bytes of valid UTF-8 |
| Two `bytes.xor` steps | 32,763 bytes |
| Sixteen `bytes.xor` steps | 4,094 bytes |

Compilation spends one unit plus one per step. Each step costs one unit
per input byte, output byte and window. Round the window count up and
count at least one, even for empty input. The default window is 4,096
input bytes. Hex encoding caps it at 2,048. UTF-8 decoding also costs one
unit plus one per input byte for validation. Smaller windows can increase
the cost. Execution charges the actual work against the same budget.
Data errors, cancellation and the host deadline can still stop a run.

## Native client

```sh
printf %s 48656c6c6f | cargo run --quiet --offline --locked -p runasmidja-cli -- \
  --recipe hex.decode@1 text.decode@1
```

This returns `Hello` without a trailing newline. The final kind is UTF-8.
Use `text.encode@1` to pass a text result to another byte operation.
For example, append `text.encode@1 hex.encode@1=upper` to produce
`48656C6C6F`. A public byte mask is written `bytes.xor@1=32`.
Operation options may appear in process listings and shell history.
Put payload only on stdin. Raw output may contain terminal controls.

## Application clients

The [step schema](operation.schema.json) describes a single entry.
A caller can inspect the complete sequence with
`runasmidja_linear::compile_draft`, then consume an immutable, single-use
`Approval` after a user action. The [runner](../../crates/runasmidja-linear/README.md)
shares its compiler and kernels across the CLI and the local Wasm worker.

For a ready [browser client](../../web/client.mjs), call the following
only after the user explicitly approves this draft and input.

```js
const steps = [
    {operation: "hex.decode", revision: 1, arguments: {}},
    {operation: "text.decode", revision: 1, arguments: {}},
];
const input = new TextEncoder().encode("48656c6c6f").buffer;
const accepted = client.runRecipe(steps, input, generation);
```

Success transfers the input buffer. Wait for the matching generation's
`output` or `error` event. A false return means submission failed. The
result supplies exact bytes, lengths, and the final `Bytes` or `Utf8`
kind. A static port mismatch fails as `incompatible_type`. An odd predicted
hex input or oversize intermediate fails as `out_of_range`. For
`invalid_digit` and `invalid_utf8`, the byte offset is within the offending
step's input. Both positions start at zero. No partial result is published.
The browser host must discard stale events and render all text inertly.

The [worker protocol](worker.md) uses a private v2 envelope. Optional
progress reports contain byte counts. The client owns acknowledgements
and never forwards incomplete pages. Its numeric slots are local to
one build. Persist IDs and revisions in any future interchange format.
Run `python3 scripts/check_browser.py` for cross-client cases and
`cargo test --locked -p runasmidja-linear` for the portable runner.
