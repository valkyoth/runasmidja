//! A local run is one approval, one immutable draft and one work ledger.
//! No callbacks can inspect intermediate bytes or publish partial output.
#![no_std]
#![forbid(unsafe_code)]

extern crate alloc;
mod execute;
mod failure;
mod sequence;

pub use sequence::Sequence;

use alloc::vec::Vec;
pub use failure::Failure;
use runasmidja_api_model::Code;
use runasmidja_core::{Budget, Counts, Error, ValueKind, seed};
pub use runasmidja_recipe::{Draft, MAX_STEPS, compile_draft, compile_with_quantum};

/// A local host supplies this once after an explicit user action. A draft
/// alone cannot call the runner. No network or provider authority is granted.
///
/// ```compile_fail
/// fn duplicate(grant: runasmidja_linear::Approval<'_>) {
///     let other = grant.clone();
/// }
/// ```
#[must_use]
pub struct Approval<'a> {
    draft: &'a [Draft<'a>],
    input: &'a [u8],
}

impl<'a> Approval<'a> {
    /// Bind exactly these immutable operations, arguments and input.
    pub const fn approve(draft: &'a [Draft<'a>], input: &'a [u8]) -> Self {
        Self { draft, input }
    }
}

/// A host can stop the run before publication. No source bytes are exposed.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Checkpoint {
    /// Zero-based position and consumed input within this step.
    Window(usize, usize),
    /// Every operation finished. The result is still private.
    Publish,
}

/// Receipt for a fully committed operation sequence.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Completed {
    /// Exact lengths of the original input and final output.
    pub counts: Counts,
    /// Representation of the published prefix.
    pub kind: ValueKind,
    /// Number of instructions completed.
    pub steps: usize,
}

/// Run the approved draft with the seed budget. The host supervises elapsed time.
pub fn run(grant: Approval<'_>, output: &mut [u8]) -> Result<Completed, Failure> {
    run_with(grant, output, &Budget::seed(), seed::WINDOW, |_| true)
}

/// Run against a caller's shared ledger. Accept only the seed bounds or
/// stricter. Return false at a checkpoint to cancel. A caller must also
/// enforce a deadline outside this synchronous function. Once started,
/// publication is a single copy without a callback. Errors leave the entire
/// destination unchanged.
pub fn run_with(
    grant: Approval<'_>,
    output: &mut [u8],
    budget: &Budget,
    quantum: usize,
    mut proceed: impl FnMut(Checkpoint) -> bool,
) -> Result<Completed, Failure> {
    if !(1..=seed::WINDOW).contains(&quantum)
        || budget.available() > seed::STATE
        || budget.remaining() > seed::FUEL
        || output.len() > seed::OUTPUT
    {
        return Err(Code::Limit.into());
    }
    let Approval { draft, input } = grant;
    let length = u64::try_from(input.len()).map_err(|_| Error::Overflow)?;
    let plan = compile_with_quantum(draft, length, budget, quantum)?;
    let size = plan.output_len();
    if size > output.len() {
        return Err(Code::Limit.into());
    }
    let _draft = budget.reserve(size_of_val(draft))?;
    let _input = budget.reserve(input.len())?;
    let _output = budget.reserve(output.len())?;
    // Each private buffer only needs the peak of its own alternating steps.
    let mut peaks = [0usize; 2];
    for (index, step) in plan.steps().iter().enumerate() {
        let peak = peaks.get_mut(index % 2).ok_or(Code::Failed)?;
        *peak = (*peak).max(step.output);
    }
    let [a, b] = peaks;
    let capacity = a
        .checked_add(b)
        .and_then(|n| n.checked_add(size_of::<[Vec<u8>; 2]>()))
        .ok_or(Error::Overflow)?;
    let _staging = budget.reserve(capacity)?;
    let mut first = stage(a)?;
    let mut second = stage(b)?;
    for (i, step) in plan.steps().iter().enumerate() {
        let (source, dest): (&[u8], &mut [u8]) = match i {
            0 => (input, &mut first),
            n if n.is_multiple_of(2) => (&second, &mut first),
            _ => (&first, &mut second),
        };
        let source = source.get(..step.input).ok_or(Code::Failed)?;
        let dest = dest.get_mut(..step.output).ok_or(Code::Failed)?;
        execute::step(
            step.operation,
            source,
            dest,
            budget,
            step.window(quantum)?,
            |consumed| proceed(Checkpoint::Window(i, consumed)),
        )
        .map_err(|e| e.at(i))?;
    }
    let data = if plan.steps().len().is_multiple_of(2) {
        second.as_slice()
    } else {
        first.as_slice()
    };
    let result = data.get(..size).ok_or(Code::Failed)?;
    let destination = output.get_mut(..size).ok_or(Code::Failed)?;
    if !proceed(Checkpoint::Publish) {
        return Err(Code::Cancelled.into());
    }
    destination.copy_from_slice(result);
    Ok(Completed {
        counts: Counts {
            consumed: input.len(),
            produced: size,
        },
        kind: plan.output_kind(),
        steps: plan.steps().len(),
    })
}

fn stage(size: usize) -> Result<Vec<u8>, Failure> {
    let mut buffer = Vec::new();
    buffer.try_reserve_exact(size).map_err(|_| Code::Limit)?;
    if buffer.capacity() != size {
        return Err(Code::Limit.into());
    }
    buffer.resize(size, 0);
    Ok(buffer)
}
