# runasmidja-core

Portable types and accounting for one bounded stream. This unpublished
EUPL-1.2 crate uses `no_std` and no allocator or third-party dependency.

- `RunId` and `Generation` reject zero and wraparound. `Offset` checks
  addition and conversion to a platform index. `ValueKind` describes a port.
- Use one `Budget` for the run. Hold each `Reservation` until the storage
  goes away. Charge operation work before acting. Spent work stays spent.
- Call `Stream::begin` with the capacities actually offered and explicit
  `End`. Commit once with checked counts and a `Status`. Keep the exact unread
  input on backpressure. Only `Finished` permits publication. Stalled retries
  cost work and zero output space cannot consume input. Errors and abandoned
  windows close the stream.

This API tracks counts. Its caller owns storage identity, charges for every
live copy, and supervises deadlines. See [limits and tests](../../docs/releases/v0.13.0-scope.md).
