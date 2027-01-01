# runasmidja-application

EUPL-1.2. Unpublished, allocation-free `no_std` application use cases.
`EngineClient` exposes capabilities, draft validation, explanation
and a single local execution with explicit approval. See
[the independent client](../../tests/clients/lib.rs) and
[wire examples](../../docs/api/README.md). No HTTP or database implementation.

`search::find_local` looks up installed operations. For saved metadata,
`search::saved_request` checks typed fields and `search::Search` verifies
current object access, publication, revisions and continuations against a
trusted view. See [search design](../../docs/SEARCH_DESIGN.md).
