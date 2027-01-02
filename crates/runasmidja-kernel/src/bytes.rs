//! Pure byte maps and bounded, strict UTF-8 admission.
use runasmidja_core::{Budget, Counts, Error, Offset, seed};

/// One output byte per source byte.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Map {
    /// Preserve the original octets.
    Copy,
    /// Toggle selected bits with a public byte mask. No confidentiality.
    Xor(u8),
}

/// Transform a complete window using caller-reserved buffers. All checks
/// precede mutation. The host tracks aggregate limits and publication.
pub fn map_window(
    input: &[u8],
    output: &mut [u8],
    map: Map,
    budget: &Budget,
) -> Result<Counts, Error> {
    budget.spend(1)?;
    if input.len() > seed::WINDOW || output.len() > seed::WINDOW {
        return Err(Error::WindowLimit);
    }
    let destination = output.get_mut(..input.len()).ok_or(Error::OutputLimit)?;
    let count = u32::try_from(input.len()).map_err(|_| Error::Overflow)?;
    budget.spend(count.checked_mul(2).ok_or(Error::Overflow)?)?;
    match map {
        Map::Copy => destination.copy_from_slice(input),
        Map::Xor(mask) => {
            for (dest, &byte) in destination.iter_mut().zip(input) {
                *dest = byte ^ mask;
            }
        }
    }
    Ok(Counts {
        consumed: input.len(),
        produced: input.len(),
    })
}

/// A payload-free UTF-8 error or resource failure.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum TextError {
    /// First invalid or incomplete sequence, in bytes from the start.
    Invalid(Offset),
    /// A declared resource bound failed.
    Contract(Error),
}

/// Check the entire bounded input as one strict UTF-8 sequence. Preserve
/// the BOM, NUL bytes and all other valid characters without normalization.
pub fn text<'a>(input: &'a [u8], budget: &Budget) -> Result<&'a str, TextError> {
    budget.spend(1).map_err(TextError::Contract)?;
    if input.len() > seed::INPUT {
        return Err(TextError::Contract(Error::InputLimit));
    }
    let n = u32::try_from(input.len()).map_err(|_| TextError::Contract(Error::Overflow))?;
    budget.spend(n).map_err(TextError::Contract)?;
    core::str::from_utf8(input).map_err(|error| match u64::try_from(error.valid_up_to()) {
        Ok(at) => TextError::Invalid(Offset::new(at)),
        Err(_) => TextError::Contract(Error::Overflow),
    })
}
