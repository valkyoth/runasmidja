# runasmidja-ports

Portable boundaries for hosted adapters. EUPL-1.2, Rust [workspace toolchain](../../rust-toolchain.toml), unpublished foundation.

Always `no_std` with no third-party dependencies.

The [project secret port](../../docs/SECRET_REFERENCES.md) binds an approved
use, workspace and key version to a single bounded delivery.

The [search contract](../../docs/api/README.md#search) separates authenticated
scope, requests, capabilities and authorized pages. Query, cursor and title
values deliberately lack debug formatting.
