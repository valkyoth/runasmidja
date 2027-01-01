//! Strict hexadecimal decoding, with no case folding beyond ASCII A–F.
use runasmidja_core::{Budget, Counts, End, Error, Offset, Status, Stream};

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
        let cost = input.len().checked_add(required).ok_or(Error::Overflow)?;
        self.budget
            .spend(u32::try_from(cost).map_err(|_| Error::Overflow)?)?;
        let mut offset = Offset::new(u64::try_from(start).map_err(|_| Error::Overflow)?);
        let mut output = staged.iter_mut();
        let mut digits = input.iter().copied();
        while let Some(high) = digits.next() {
            let high = digit(high, offset)?;
            let low = digits.next().ok_or(DecodeError::MissingDigit(offset))?;
            let low = digit(low, offset.advance(1)?)?;
            let byte = output.next().ok_or(Error::OutputLimit)?;
            *byte = (high << 4) | low;
            offset = offset.advance(2)?;
        }
        let status = match end {
            End::More => Status::NeedInput,
            End::Eof => Status::Finished,
        };
        Ok(window.commit(input.len(), required, status)?)
    }
}
