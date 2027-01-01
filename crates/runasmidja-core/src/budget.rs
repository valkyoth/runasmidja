//! One ledger per run. A borrowed reservation can only refund its own ledger.
use crate::{Error, seed};
use core::cell::Cell;

/// Single-threaded capacity and work limits shared by every step of one run.
///
/// The budget is deliberately not clonable. State credit is recoverable,
/// while work is charged before invoking a step and never replenished.
///
/// ```compile_fail
/// let run = runasmidja_core::Budget::seed();
/// let _duplicate = run.clone();
/// ```
#[derive(Debug)]
pub struct Budget {
    free: Cell<u32>,
    fuel: Cell<u32>,
}

impl Budget {
    /// New ledger with explicit byte and work limits, including zero.
    pub const fn new(state_bytes: u32, work: u32) -> Self {
        Self {
            free: Cell::new(state_bytes),
            fuel: Cell::new(work),
        }
    }

    /// Use the fixed initial profile.
    pub const fn seed() -> Self {
        Self::new(seed::STATE, seed::FUEL)
    }

    /// Unreserved bytes available to this run.
    pub fn available(&self) -> u32 {
        self.free.get()
    }

    /// Remaining nonrefundable work.
    pub fn remaining(&self) -> u32 {
        self.fuel.get()
    }

    /// Charge work before execution. Failure leaves the previous balance intact.
    pub fn spend(&self, units: u32) -> Result<(), Error> {
        let next = self
            .remaining()
            .checked_sub(units)
            .ok_or(Error::WorkLimit)?;
        self.fuel.set(next);
        Ok(())
    }

    /// Reserve capacity before use. Hold the returned guard for its entire lifetime.
    pub fn reserve(&self, capacity: usize) -> Result<Reservation<'_>, Error> {
        let bytes = u32::try_from(capacity).map_err(|_| Error::StateLimit)?;
        let next = self
            .available()
            .checked_sub(bytes)
            .ok_or(Error::StateLimit)?;
        self.free.set(next);
        Ok(Reservation { owner: self, bytes })
    }
}

/// A claim on a single ledger. Drop returns the bytes once.
///
/// ```compile_fail
/// let run = runasmidja_core::Budget::seed();
/// if let Ok(credit) = run.reserve(100) {
///     drop(credit);
///     drop(credit);
/// }
/// ```
#[derive(Debug)]
#[must_use = "hold the reservation until the backing storage is no longer live"]
pub struct Reservation<'a> {
    owner: &'a Budget,
    bytes: u32,
}

impl Reservation<'_> {
    /// The number of bytes covered by this claim.
    pub const fn capacity(&self) -> u32 {
        self.bytes
    }
}

impl Drop for Reservation<'_> {
    fn drop(&mut self) {
        // Private linear guards cannot exceed the original capacity. A lost
        // guard can only lose credit. Fail closed even on an invariant violation.
        let free = self.owner.available().checked_add(self.bytes);
        self.owner.free.set(free.unwrap_or_default());
    }
}
