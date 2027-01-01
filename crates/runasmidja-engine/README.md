# runasmidja-engine

EUPL-1.2. Unpublished, allocation-free `no_std` execution.

`decode_hex(input, output)` runs `hex.decode` revision 1. Input is a
slice of 0–32,768 ASCII digits from `0–9`, `a–f` and `A–F`. Each pair
produces one byte. No whitespace, prefixes or implicit correction.
Supply a destination at least half the input length and at most 64 KiB.
Only the produced prefix changes on success. A capacity, input or work
error leaves the destination intact. `decode_hex_with_budget` accepts a
shared work and capacity ledger. The caller supervises elapsed time.

This fixed operation reserves 16 KiB of stack staging even on a short
input. Size the host stack accordingly. See [the scope](../../docs/releases/v0.14.0-scope.md).
