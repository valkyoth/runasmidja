//! Compile bounded, inert recipe metadata on a no_std host with an allocator.
//! The fixed-window kernel has no dependency on this crate. A plan contains
//! neither payloads nor execution authority.
#![no_std]
#![forbid(unsafe_code)]

extern crate alloc;
use alloc::vec::Vec;
use runasmidja_api_model::Recipe;
use runasmidja_core::{Budget, Error, Reservation, seed};
use runasmidja_kernel::hex;

/// Inclusive count of source operations accepted in one draft.
pub const MAX_STEPS: usize = 16;

/// A validated operation and its exact semantic revision.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[non_exhaustive]
pub enum Operation {
    /// Strict byte-pair decoding, revision one.
    DecodeHex,
}

/// Immutable size predictions for one compiled instruction.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Step {
    /// Admitted operation.
    pub operation: Operation,
    /// Exact source length in bytes.
    pub input: usize,
    /// Result length if execution succeeds.
    pub output: usize,
}

/// Payload-free failures. Positions are zero-based step indices.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[non_exhaustive]
pub enum CompileError {
    /// Empty draft or too many operations.
    Steps,
    /// Unknown operation at this position.
    Operation(usize),
    /// Unsupported semantic revision.
    Revision(usize),
    /// The size cannot satisfy this operation.
    Length(usize),
    /// Allocation refused or capacity different from the admitted size.
    Allocation,
    /// The shared resource budget or source limit was exceeded.
    Limit(Error),
}

impl From<Error> for CompileError {
    fn from(error: Error) -> Self {
        Self::Limit(error)
    }
}

/// A plan owns bounded storage and releases its charge on drop. It cannot
/// outlive its run's ledger or be cloned to bypass the reservation.
///
/// ```compile_fail
/// fn duplicate(plan: runasmidja_recipe::Plan<'_>) {
///     let other = plan.clone();
/// }
/// ```
pub struct Plan<'a> {
    // Drop the storage before returning its credit.
    steps: Vec<Step>,
    storage: Reservation<'a>,
}

impl Plan<'_> {
    /// The entire validated sequence. No caller-supplied names are retained.
    pub fn steps(&self) -> &[Step] {
        &self.steps
    }

    /// Bytes charged for the plan object and all Vec slots.
    pub fn reserved_bytes(&self) -> u32 {
        self.storage.capacity()
    }
}

/// Validate a complete draft before requesting storage. Never opens a host
/// capability or reads the source bytes. The caller accounts for the borrowed
/// draft and input separately. Charges one admission unit and one unit per
/// instruction. Execution must keep the same run budget.
pub fn compile<'a>(
    draft: &[Recipe<'_>],
    input_bytes: u64,
    budget: &'a Budget,
) -> Result<Plan<'a>, CompileError> {
    budget.spend(1)?;
    if !(1..=MAX_STEPS).contains(&draft.len()) {
        return Err(CompileError::Steps);
    }
    let input = usize::try_from(input_bytes).map_err(|_| Error::InputLimit)?;
    if input > seed::INPUT {
        return Err(Error::InputLimit.into());
    }
    budget.spend(u32::try_from(draft.len()).map_err(|_| Error::Overflow)?)?;
    let mut length = input;
    for (index, recipe) in draft.iter().enumerate() {
        if recipe.operation.as_str() != hex::ID {
            return Err(CompileError::Operation(index));
        }
        if recipe.revision.get() != hex::REVISION {
            return Err(CompileError::Revision(index));
        }
        if !length.is_multiple_of(2) {
            return Err(CompileError::Length(index));
        }
        length /= 2;
    }
    let charge = size_of::<Step>()
        .checked_mul(draft.len())
        .and_then(|bytes| bytes.checked_add(size_of::<Plan<'_>>()))
        .ok_or(Error::Overflow)?;
    let storage = budget.reserve(charge)?;
    let mut steps = slots(draft.len())?;
    let mut length = input;
    for _ in draft {
        steps.push(Step {
            operation: Operation::DecodeHex,
            input: length,
            output: length / 2,
        });
        length /= 2;
    }
    Ok(Plan { steps, storage })
}

fn slots(n: usize) -> Result<Vec<Step>, CompileError> {
    let mut steps = Vec::new();
    steps
        .try_reserve_exact(n)
        .map_err(|_| CompileError::Allocation)?;
    if steps.capacity() != n {
        return Err(CompileError::Allocation);
    }
    Ok(steps)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn allocation_capacity_overflow_is_fallible() {
        assert_eq!(slots(usize::MAX), Err(CompileError::Allocation));
    }
}
