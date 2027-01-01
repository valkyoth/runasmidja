//! Portable facade for Runasmidja.
//!
//! The core exposes checked identities and single-stream accounting.
#![no_std]
#![forbid(unsafe_code)]

/// Portable domain foundations.
pub use runasmidja_core as core;
/// Replaceable cryptographic boundary.
pub use runasmidja_crypto as crypto;
/// Replaceable HTML boundary.
pub use runasmidja_html as html;
/// Host integration contracts.
pub use runasmidja_ports as ports;
