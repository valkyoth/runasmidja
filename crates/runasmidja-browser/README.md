# runasmidja-browser

EUPL-1.2. Unpublished Wasm adapter for [the local client](../../web/client.mjs).

Use `python3 scripts/serve_local.py` from the repository root after installing
the [browser prerequisites](../../README.md#local-quick-start). The builder
selects six Rust functions by compiler-generated symbol and links a fixed
32-page memory. No global name override, pointer ABI or runtime dependency.
The adapter uses the Rust standard library for thread-local state. The
kernel and seed engine remain allocation-free. The linear profile uses
bounded, fallible allocation.

Create one instance per submission. `seed_push(index, byte)` admits one byte
in order. `seed_finish(length, run, generation)` checks length and host identifiers once. Zero through 16,384
means success. The high word 1 or 2 denotes invalid digit or missing partner
and the low word gives its zero-based position. `seed_read(index)` exposes
only complete results. All functions use `u32::MAX` as the rejection sentinel.
For a local catalogue request, call `seed_find(length, run, generation)`
instead of `seed_finish`. This closes the message with no readable output
bytes. Hits are one-based catalogue positions, zero means no match and
`0x30000` denotes invalid text. Limit the transferred term to 128 bytes.
Add `linear_step` entries before input for a [linear recipe](../../docs/api/linear.md).
`linear_finish` checks step count and identities, then publishes up to
65,536 bytes or returns a packed code with one-based step and byte
positions. Zero in a position field means absent.
The worker owns the memory and can inspect it. This interface is internal.
