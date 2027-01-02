//! Fixed-window kernels for portable execution.
//!
//! Kernel destinations are private staging. Use the engine for atomic results.
#![no_std]
#![forbid(unsafe_code)]

pub mod bytes;
pub mod hex;
