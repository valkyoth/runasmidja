//! Strict hexadecimal decoding, with no case folding beyond ASCII A–F.
use runasmidja_core::{Budget, Capabilities, Counts, End, Error, Offset, Shape, Status, Stream};

mod encode;
mod incremental;
pub use encode::{Case, ENCODE_ID, ENCODE_REVISION, encode_window};
pub use incremental::Incremental;

/// Forward-only, bounded carry.
pub const SHAPE: Shape = Shape::Streaming;
/// No external resources needed.
pub const REQUIRES: Capabilities = Capabilities::NONE;

/// Stable identifier for the initial byte operation.
pub const ID: &str = "hex.decode";
/// Revision one accepts exactly an even number of ASCII hex digits.
pub const REVISION: u32 = 1;

/// Error locations use zero-based source byte offsets. No payload is copied.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[non_exhaustive]
pub enum DecodeError {
    /// A byte outside ASCII hexadecimal.
    InvalidDigit(Offset),
    /// The last digit needs a partner.
    MissingDigit(Offset),
    /// A resource or progress constraint failed.
    Contract(Error),
}

impl From<Error> for DecodeError {
    fn from(error: Error) -> Self {
        Self::Contract(error)
    }
}

fn digit(value: u8, offset: Offset) -> Result<u8, DecodeError> {
    match value {
        b'0'..=b'9' => Ok(value - b'0'),
        b'a'..=b'f' => Ok(value - b'a' + 10),
        b'A'..=b'F' => Ok(value - b'A' + 10),
        _ => Err(DecodeError::InvalidDigit(offset)),
    }
}

#[derive(Clone, Copy)]
struct High {
    digit: u8,
    at: Offset,
}

// Both host profiles share the grammar, work charges and absolute offsets.
// The input prefix and the exact number of resulting bytes are known up front.
fn decode_prefix(
    budget: &Budget,
    high: &mut Option<High>,
    start: usize,
    input: &[u8],
    staged: &mut [u8],
) -> Result<usize, DecodeError> {
    let count = input
        .len()
        .checked_add(usize::from(high.is_some()))
        .ok_or(Error::Overflow)?
        / 2;
    let cost = input.len().checked_add(count).ok_or(Error::Overflow)?;
    budget.spend(u32::try_from(cost).map_err(|_| Error::Overflow)?)?;
    let mut at = Offset::new(u64::try_from(start).map_err(|_| Error::Overflow)?);
    let mut output = staged.iter_mut();
    for &byte in input {
        let value = digit(byte, at)?;
        if let Some(first) = high.take() {
            *output.next().ok_or(Error::OutputLimit)? = (first.digit << 4) | value;
        } else {
            *high = Some(High { digit: value, at });
        }
        at = at.advance(1)?;
    }
    Ok(count)
}

/// A pair-aligned stream for the fixed seed. The caller pre-reserves storage.
pub struct Decoder<'a> {
    budget: &'a Budget,
    stream: Stream<'a>,
}

impl<'a> Decoder<'a> {
    /// Share the execution budget for all windows.
    pub const fn new(budget: &'a Budget) -> Self {
        Self {
            budget,
            stream: Stream::new(budget),
        }
    }

    /// Decode one whole window into private staging. Only the final window can
    /// contain an unmatched digit, which is an error. On any failure discard
    /// all staged bytes. Counts are cumulative, including the current window.
    pub fn step(
        &mut self,
        input: &[u8],
        staged: &mut [u8],
        end: End,
    ) -> Result<Counts, DecodeError> {
        let start = self.stream.counts().consumed;
        let window = self.stream.begin(input.len(), staged.len(), end)?;
        let required = input.len() / 2;
        if staged.len() < required {
            return Err(Error::OutputLimit.into());
        }
        if end == End::More && !input.len().is_multiple_of(2) {
            return Err(Error::InvalidProgress.into());
        }
        let mut high = None;
        let produced = decode_prefix(self.budget, &mut high, start, input, staged)?;
        if let Some(high) = high {
            return Err(DecodeError::MissingDigit(high.at));
        }
        let status = match end {
            End::More => Status::NeedInput,
            End::Eof => Status::Finished,
        };
        Ok(window.commit(input.len(), produced, status)?)
    }
}
