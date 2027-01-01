# runasmidja-server

Linux health probe scaffold for Runasmidja. EUPL-1.2, Rust [workspace toolchain](../../rust-toolchain.toml), unpublished foundation.

Uses `std` for Linux process and I/O integration.

Only the serial development health check is implemented. Keep it private.
The single two-second connection budget covers reads and writes, with a
4 KiB request limit. See [local verification](../../README.md#development).
