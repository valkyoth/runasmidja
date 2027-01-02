# runasmidja-recipe

EUPL-1.2. Unpublished `no_std` library with `alloc`. The kernel, engine
and default facade remain separate allocation-free dependencies.

`compile(draft, input_bytes, &budget)` validates one to 16 strict hex
decode steps at revision 1. The source must fit 32 KiB. Each intermediate
must have an even length before decoding. A successful plan predicts
lengths only. Invalid data can still fail execution. Step indices start
at zero. No payload, worker or execution authority enters the compiler.

Draft storage belongs to the caller. Admission spends one unit plus one
per admitted operation. The plan holds a reservation for its object and
every instruction slot. Validation precedes `try_reserve_exact`. Extra
reported capacity is rejected. Allocation overhead, stack space and an
allocator that aborts instead of returning failure remain host concerns.
Dropping a plan releases its storage but never restores spent work.

Run `cargo test --locked -p runasmidja-recipe`. See the [profile matrix](../../docs/CARGO_POLICY.md).
