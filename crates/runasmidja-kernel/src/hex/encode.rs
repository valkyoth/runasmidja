use runasmidja_core::{Budget, Counts, Error, seed};

/// Encode arbitrary bytes as ASCII hexadecimal pairs.
pub const ENCODE_ID: &str = "hex.encode";
/// Revision one has no prefix or delimiters.
pub const ENCODE_REVISION: u32 = 1;

/// Letter choice for nibble values 10–15.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Case {
    /// ASCII a–f.
    Lower,
    /// ASCII A–F.
    Upper,
}

fn digit(value: u8, case: Case) -> u8 {
    // Only the low four bits are significant, even in a byte's second digit.
    match value & 15 {
        n @ 0..=9 => b'0' + n,
        n => match case {
            Case::Lower => b'a' + (n - 10),
            Case::Upper => b'A' + (n - 10),
        },
    }
}

/// Encode a complete, caller-reserved window into private staging. Accept
/// up to 2,048 bytes. Each requires two bytes of destination credit. The
/// caller enforces aggregate run limits and publication after the last window.
pub fn encode_window(
    input: &[u8],
    destination: &mut [u8],
    case: Case,
    budget: &Budget,
) -> Result<Counts, Error> {
    budget.spend(1)?;
    if input.len() > seed::WINDOW / 2 || destination.len() > seed::WINDOW {
        return Err(Error::WindowLimit);
    }
    let produced = input.len().checked_mul(2).ok_or(Error::Overflow)?;
    let output = destination.get_mut(..produced).ok_or(Error::OutputLimit)?;
    let cost = input.len().checked_add(produced).ok_or(Error::Overflow)?;
    budget.spend(u32::try_from(cost).map_err(|_| Error::Overflow)?)?;
    for (&byte, pair) in input.iter().zip(output.as_chunks_mut::<2>().0) {
        *pair = [digit(byte >> 4, case), digit(byte, case)];
    }
    Ok(Counts {
        consumed: input.len(),
        produced,
    })
}
