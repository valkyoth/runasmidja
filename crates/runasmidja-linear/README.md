# runasmidja-linear

EUPL-1.2. Unpublished `no_std` runner with fallible `alloc` storage.
See [linear client examples](../../docs/api/linear.md). Call `run` with
one `Approval`, or `run_with` to tighten the ledger, choose a source
quantum of 1–4,096 bytes and stop at a checkpoint.

Compilation predicts every intermediate kind and length and checks the
total work for the selected quantum before the first kernel. The ledger
tracks the plan, borrowed draft slots, input, output, two staging vectors,
and pending decoder state. Admission charges one work unit per compilation
and one per step. Each kernel window spends one plus processed input and
potential output bytes. UTF-8 validation costs one plus the whole input
length. A final copy of up to 64 KiB publishes the previously charged output.
Host buffers outside supplied slices, text backing for draft fields,
allocator overhead, stack frames, Wasm pages and transport copies are
separate. No secure erasure or interruption within a kernel is promised.

Use `cargo test --locked -p runasmidja-linear`. Tests cover live capacity,
aggregate fuel, tiny windows, publication and cancellation at every boundary.
