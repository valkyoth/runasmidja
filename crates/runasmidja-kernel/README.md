# runasmidja-kernel

EUPL-1.2. Unpublished, allocation-free `no_std` kernels.

`hex::Decoder` accepts pair-aligned input windows up to 4,096 bytes and
explicit EOF. It charges the shared run ledger before decoding. The caller
must reserve source and staging storage before use and discard all staged
bytes on failure. Error offsets are absolute, zero-based source bytes.
Use the [engine](../runasmidja-engine/README.md) for all-or-nothing publication.
