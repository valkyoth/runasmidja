# runasmidja

Portable facade for Runasmidja. EUPL-1.2, Rust [workspace toolchain](../../rust-toolchain.toml), unpublished foundation.

Always `no_std` with no third-party dependencies. Use
`runasmidja::engine::decode_hex` for [strict decoding](../runasmidja-engine/README.md).
[Local clients](../runasmidja-application/README.md) should use the
`application` and `api` exports for validated commands and explicit
per-run approval. The [Web API design](../../docs/WEB_API.md) keeps HTTP types in hosted adapters.
