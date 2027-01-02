//! Portable facade for Runasmidja.
//!
//! One bounded hexadecimal decoder and replaceable integration boundaries.
#![no_std]
#![forbid(unsafe_code)]

/// Typed versioned request and artifact metadata.
pub use runasmidja_api_model as api;
/// Application commands and local execution.
pub use runasmidja_application as application;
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
/// Installed operation metadata and inert argument validation.
pub use runasmidja_operation as operation;
/// Host integration contracts.
pub use runasmidja_ports as ports;
