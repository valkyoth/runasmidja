//! Portable facade for Runasmidja.
//!
//! One bounded hexadecimal decoder and replaceable integration boundaries.
#![no_std]
#![forbid(unsafe_code)]

/// Portable domain foundations.
pub use runasmidja_core as core;
/// Replaceable cryptographic boundary.
pub use runasmidja_crypto as crypto;
/// Single-step execution with atomic output.
pub use runasmidja_engine as engine;
/// Replaceable HTML boundary.
pub use runasmidja_html as html;
/// Fixed-window operations for engine implementations.
pub use runasmidja_kernel as kernel;
/// Host integration contracts.
pub use runasmidja_ports as ports;
