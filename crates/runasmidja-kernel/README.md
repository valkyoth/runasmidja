# runasmidja-kernel

EUPL-1.2. Unpublished, allocation-free `no_std` kernels.

Use `hex::Incremental::new(&budget)` with `step(input, staged, end, control)`.
Each slice is at most 4,096 bytes. `Control::Run(n)` permits 1–4,096
source bytes. `Control::Cancel` discards live state and closes the stream.
Advance by `delta.consumed` and retain exactly `delta.produced` output bytes
in private staging. The caller keeps the unread suffix unchanged.

| Status | Next call |
| --- | --- |
| `NeedInput` | Offer the next window, possibly empty. Only `End::Eof` ends input. |
| `NeedOutput` | Present the unread suffix again with fresh destination credit. |
| `Yield` | Return to the host before resuming the unread suffix. |
| `Finished` | Publish once and never reuse the stream. |

Once EOF is declared, all retries must declare EOF and present exactly
the remaining length. The stream reserves its state including a pending
digit and offset. A terminal result releases it. Dropping a paused decoder
also returns its credit. The host discards any staging on error, cancellation
or abandonment. A zero-capacity output consumes no input and can exhaust
the shared work budget on retries. See [the scope](../../docs/releases/v0.22.0-scope.md).

`hex::Decoder` accepts pair-aligned input windows up to 4,096 bytes and
explicit EOF. It charges the shared run ledger before decoding. The caller
must reserve source and staging storage before use and discard all staged
bytes on failure. Error offsets are absolute, zero-based source bytes.
`hex::encode_window` accepts up to 2,048 input bytes, a destination of
up to 4,096 bytes and an explicit `Case`. The caller reserves both buffers.
Each input byte requires two destination bytes. An error leaves the destination
untouched. This lower-level entry point only accounts for its own window.

Use the [engine](../runasmidja-engine/README.md) for all-or-nothing publication.
