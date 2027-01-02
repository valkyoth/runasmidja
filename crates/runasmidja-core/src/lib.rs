//! Allocation-free contracts for a bounded, single-stream transformation.
//!
//! The host owns authentication, memory allocation and elapsed-time supervision.
//! The portable kernel owns byte counts, live reservations and monotonic work.
#![no_std]
#![forbid(unsafe_code)]

mod budget;
mod ports;
mod stream;
mod value;

pub use budget::{Budget, Reservation};
pub use ports::{Capabilities, MAX_PORTS, Ports, Shape};
pub use stream::{Control, Counts, End, Progress, Status, Stream, Window};
pub use value::{Error, Generation, Offset, RunId, ValueKind};

/// Limits of the initial one-operation profile.
pub mod seed {
    /// Total source bytes.
    pub const INPUT: usize = 32 * 1024;
    /// Total result bytes.
    pub const OUTPUT: usize = 64 * 1024;
    /// Maximum bytes offered per input or output window.
    pub const WINDOW: usize = 4 * 1024;
    /// Peak tracked bytes including input, staging, scratch and output.
    pub const STATE: u32 = 256 * 1024;
    /// Nonrefundable units of work per run.
    pub const FUEL: u32 = 128 * 1024;
    /// Wall-clock budget enforced by the host supervisor.
    pub const DEADLINE_MS: u32 = 2_000;
}
