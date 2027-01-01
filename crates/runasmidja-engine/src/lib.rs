//! One atomic, bounded operation. No scheduler or implicit host capabilities.
#![no_std]
#![forbid(unsafe_code)]

use runasmidja_core::{Budget, Counts, End, Error, seed};
pub use runasmidja_kernel::hex::DecodeError;
use runasmidja_kernel::hex::Decoder;

/// A complete valid input produces at most this many bytes.
pub const HEX_CAPACITY: usize = seed::INPUT / 2;

/// Decode one strict hexadecimal input. The destination stays unchanged on
/// error. On success only the produced prefix is replaced.
///
/// ```
/// let mut output = [0; 5];
/// let result = runasmidja_engine::decode_hex(b"48656c6c6f", &mut output)?;
/// assert_eq!(&output[..result.produced], b"Hello");
/// # Ok::<(),runasmidja_engine::DecodeError>(())
/// ```
pub fn decode_hex(input: &[u8], output: &mut [u8]) -> Result<Counts, DecodeError> {
    decode_hex_with_budget(input, output, &Budget::seed())
}

/// Use a caller's shared ledger. Storage beyond the supplied slices is owned
/// and accounted for by the host. Work stays spent on malformed input.
pub fn decode_hex_with_budget(
    input: &[u8],
    output: &mut [u8],
    budget: &Budget,
) -> Result<Counts, DecodeError> {
    if input.len() > seed::INPUT {
        return Err(Error::InputLimit.into());
    }
    if output.len() > seed::OUTPUT || output.len() < input.len() / 2 {
        return Err(Error::OutputLimit.into());
    }
    let _source = budget.reserve(input.len())?;
    let _destination = budget.reserve(output.len())?;
    let _decoder = budget.reserve(size_of::<Decoder<'_>>())?;
    let _stage = budget.reserve(HEX_CAPACITY)?;
    execute(input, output, budget)
}

// Admission precedes creation of the fixed staging array. Keep it private until
// the kernel consumes explicit EOF and all terminal counts have been checked.
#[inline(never)]
fn execute(input: &[u8], output: &mut [u8], budget: &Budget) -> Result<Counts, DecodeError> {
    let mut staged = [0u8; HEX_CAPACITY];
    let mut decoder = Decoder::new(budget);
    let mut counts = Counts::default();
    loop {
        let unread = input.get(counts.consumed..).ok_or(Error::InvalidProgress)?;
        let size = unread.len().min(seed::WINDOW);
        let end = if size == unread.len() {
            End::Eof
        } else {
            End::More
        };
        let source = unread.get(..size).ok_or(Error::InvalidProgress)?;
        let destination = staged
            .get_mut(counts.produced..)
            .and_then(|bytes| bytes.get_mut(..size / 2))
            .ok_or(Error::OutputLimit)?;
        counts = decoder.step(source, destination, end)?;
        if end == End::Eof {
            break;
        }
    }
    if counts.consumed != input.len() || counts.produced != input.len() / 2 {
        return Err(Error::InvalidProgress.into());
    }
    let bytes = staged.get(..counts.produced).ok_or(Error::OutputLimit)?;
    output
        .get_mut(..counts.produced)
        .ok_or(Error::OutputLimit)?
        .copy_from_slice(bytes);
    Ok(counts)
}
