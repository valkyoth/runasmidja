//! Compile bounded, inert recipe metadata on a no_std host with an allocator.
//! The fixed-window kernel has no dependency on this crate. A plan contains
//! neither payloads nor execution authority.
#![no_std]
#![forbid(unsafe_code)]

extern crate alloc;
use alloc::vec::Vec;
use runasmidja_api_model::{Code, Field, Recipe};
use runasmidja_core::{Budget, Error, Reservation, ValueKind, seed};
/// Exact bound instruction, including public arguments.
pub use runasmidja_operation::Instruction as Operation;
use runasmidja_operation::{bind, resolve};

/// Inclusive count of source operations accepted in one draft.
pub const MAX_STEPS: usize = 16;

/// One inert draft. Only one public, optional field can be represented.
/// Duplicate keys must be rejected before constructing a draft.
#[derive(Clone, Copy)]
pub struct Draft<'a> {
    /// Checked identity and revision.
    pub recipe: Recipe<'a>,
    /// A named scalar. Missing required arguments fail compilation.
    pub argument: Option<Field<'a>>,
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
    /// Required, unknown or invalid arguments.
    Argument(usize),
    /// A port needs an explicit conversion.
    Type(usize),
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

    /// Exact predicted byte length at publication.
    pub fn output_len(&self) -> usize {
        self.steps.last().map_or(0, |step| step.output)
    }

    /// The final result is text only after strict UTF-8 admission.
    pub fn output_kind(&self) -> ValueKind {
        if self
            .steps
            .last()
            .is_some_and(|step| step.operation == Operation::DecodeText)
        {
            ValueKind::Utf8
        } else {
            ValueKind::Bytes
        }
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
    checked(draft, input_bytes, budget, |&recipe| Draft {
        recipe,
        argument: None,
    })
}

/// Check the entire typed sequence from an initial byte source. Predict
/// sizes before allocating a plan. Invalid payload bytes remain a runtime
/// error because no payload exists at this boundary.
pub fn compile_draft<'a>(
    draft: &[Draft<'_>],
    input_bytes: u64,
    budget: &'a Budget,
) -> Result<Plan<'a>, CompileError> {
    checked(draft, input_bytes, budget, |&row| row)
}

fn checked<'a, 'd, T>(
    draft: &[T],
    input_bytes: u64,
    budget: &'a Budget,
    item: impl Fn(&T) -> Draft<'d>,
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
    // The mapping is a private projection of immutable, borrowed values.
    // Avoid allocating rejected drafts or storing caller text in the plan.
    let walk = |accept: &mut dyn FnMut(Step)| -> Result<(), CompileError> {
        let mut length = input;
        let mut kind = ValueKind::Bytes;
        for (index, row) in draft.iter().enumerate() {
            let op = item(row);
            let mapping = |code| match code {
                Code::Operation => CompileError::Operation(index),
                Code::Revision => CompileError::Revision(index),
                _ => CompileError::Argument(index),
            };
            let descriptor = resolve(op.recipe).map_err(mapping)?;
            let operation = bind(op.recipe, op.argument.as_slice()).map_err(mapping)?;
            if descriptor.input != kind {
                return Err(CompileError::Type(index));
            }
            if length > descriptor.input_limit {
                return Err(CompileError::Length(index));
            }
            let output = match operation {
                Operation::DecodeHex if !length.is_multiple_of(2) => {
                    return Err(CompileError::Length(index));
                }
                Operation::DecodeHex => length / 2,
                Operation::EncodeHex(_) => length.checked_mul(2).ok_or(Error::Overflow)?,
                Operation::DecodeText | Operation::EncodeText | Operation::Xor(_) => length,
            };
            if output > descriptor.output_limit {
                return Err(CompileError::Length(index));
            }
            accept(Step {
                operation,
                input: length,
                output,
            });
            kind = descriptor.output;
            length = output;
        }
        Ok(())
    };
    walk(&mut |_| {})?;
    let charge = size_of::<Step>()
        .checked_mul(draft.len())
        .and_then(|bytes| bytes.checked_add(size_of::<Plan<'_>>()))
        .ok_or(Error::Overflow)?;
    let storage = budget.reserve(charge)?;
    let mut steps = slots(draft.len())?;
    walk(&mut |step| steps.push(step))?;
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
