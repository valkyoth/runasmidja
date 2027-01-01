//! Portable boundaries for hosted adapters.
#![no_std]
#![forbid(unsafe_code)]

/// Bounded metadata search across interchangeable hosted adapters.
pub mod search;

/// Bounded, purpose-specific delivery of project credentials to trusted consumers.
pub mod secrets;
