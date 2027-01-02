//! Checked, positional progress for synchronous kernels. No host handles.
use crate::{End, Error, Status, seed};

/// Maximum ports in either direction in a single admitted instruction.
pub const MAX_PORTS: usize = 4;

/// Storage and traversal pattern, independent of host authority.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Shape {
    /// Incremental output from forward-only input.
    Streaming,
    /// Accumulate an answer and publish at explicit end of input.
    Reduction,
    /// Retain a bounded look-around or record.
    BoundedWindow,
    /// Re-read stable input ranges.
    Seekable,
    /// Admit all bounded input before starting.
    WholeInput,
}

/// Declared host requirements only. This never grants a capability. The host
/// must arrange bounded, cancellable access outside a synchronous step.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub struct Capabilities {
    /// Outbound communication.
    pub network: bool,
    /// A scoped secret reference.
    pub secrets: bool,
    /// Durable read or write authority.
    pub persistence: bool,
    /// Approved randomness source.
    pub entropy: bool,
}

impl Capabilities {
    /// A pure operation needs no host capability.
    pub const NONE: Self = Self {
        network: false,
        secrets: false,
        persistence: false,
        entropy: false,
    };
}

/// Per-call counts in port order. Only the declared used prefix of each
/// output is valid. Validates a report, without granting credit or advancing
/// a ledger. Multi-port adapters still own cross-call skew and join policy.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Ports<const I: usize, const O: usize> {
    consumed: [usize; I],
    produced: [usize; O],
    status: Status,
}

impl<const I: usize, const O: usize> Ports<I, O> {
    /// Check all lengths including empty ports. A zero-credit call consumes
    /// no input. Every input must reach its own explicit EOF to finish.
    pub fn check(
        input: [(usize, End); I],
        output: [usize; O],
        consumed: [usize; I],
        produced: [usize; O],
        status: Status,
    ) -> Result<Self, Error> {
        if !(1..=MAX_PORTS).contains(&I)
            || !(1..=MAX_PORTS).contains(&O)
            || input.iter().any(|&(n, _)| n > seed::WINDOW)
            || output.iter().any(|&n| n > seed::WINDOW)
        {
            return Err(Error::WindowLimit);
        }
        let input_pairs = input.iter().zip(consumed.iter());
        let output_pairs = output.iter().zip(produced.iter());
        if input_pairs.clone().any(|((size, _), n)| n > size)
            || output_pairs.clone().any(|(size, n)| n > size)
            || (output.iter().all(|n| *n == 0) && consumed.iter().any(|n| *n != 0))
        {
            return Err(Error::InvalidProgress);
        }
        let valid = match status {
            Status::NeedInput => input_pairs
                .clone()
                .any(|((size, end), n)| n == size && *end == End::More),
            Status::NeedOutput => output_pairs.clone().any(|(size, n)| n == size),
            Status::Yield => true,
            Status::Finished => input_pairs
                .clone()
                .all(|((size, end), n)| n == size && *end == End::Eof),
        };
        if !valid {
            return Err(Error::InvalidProgress);
        }
        Ok(Self {
            consumed,
            produced,
            status,
        })
    }

    /// Elements consumed from each input, in descriptor order.
    pub const fn consumed(&self) -> &[usize; I] {
        &self.consumed
    }

    /// Bytes available on each output, in descriptor order.
    pub const fn produced(&self) -> &[usize; O] {
        &self.produced
    }

    /// Next host action. Yield remains subject to admission fuel.
    pub const fn status(&self) -> Status {
        self.status
    }
}
