//! Fixed-buffer kernel vectors executed natively and by check_portable_vectors.
#![no_std]
#![forbid(unsafe_code)]
use runasmidja_core::{Budget, Counts, End, Error, Offset, seed};
use runasmidja_kernel::hex::{DecodeError, Decoder};

#[cfg(not(test))]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop()
    }
}

/// The harness expects a 32-bit pointer width on Thumb and Wasm.
pub extern "C" fn verify_checkpoint(n: u32) -> u32 {
    if cases(n) == Ok(true) { usize::BITS } else { 0 }
}

fn cases(n: u32) -> Result<bool, DecodeError> {
    let count = usize::try_from(n).map_err(|_| Error::Overflow)?;
    let source = [b'd'; seed::WINDOW + 1];
    let mut output = [0x33; seed::WINDOW / 2 + 1];
    let budget = Budget::seed();
    let mut decoder = Decoder::new(&budget);
    let slice = source.get(..count).unwrap_or(&source);
    let result = decoder.step(slice, &mut output, End::Eof);
    let expected = if count > seed::WINDOW {
        Err(DecodeError::Contract(Error::WindowLimit))
    } else if count.is_multiple_of(2) {
        Ok(Counts {
            consumed: count,
            produced: count / 2,
        })
    } else {
        Err(DecodeError::MissingDigit(Offset::new(u64::from(n) - 1)))
    };
    if result != expected || decoder.step(b"", &mut [], End::Eof) != Err(Error::Closed.into()) {
        return Ok(false);
    }
    let written = if count > seed::WINDOW { 0 } else { count / 2 };
    for (i, &byte) in output.iter().enumerate() {
        if byte != if i < written { 0xdd } else { 0x33 } {
            return Ok(false);
        }
    }

    let mut decoder = Decoder::new(&budget);
    let mut bytes = [0_u8; 3];
    let counts = decoder.step(b"0041fF", &mut bytes, End::More)?;
    if counts
        != (Counts {
            consumed: 6,
            produced: 3,
        })
        || bytes != [0, 65, 255]
    {
        return Ok(false);
    }
    if decoder.step(b"4z", &mut bytes, End::Eof) != Err(DecodeError::InvalidDigit(Offset::new(7))) {
        return Ok(false);
    }
    let low = Budget::new(0, 3);
    let mut short = [7];
    Ok(
        Decoder::new(&low).step(b"00", &mut short, End::Eof) == Err(Error::WorkLimit.into())
            && short == [7]
            && low.remaining() == 2
            && Decoder::new(&budget).step(b"ff", &mut [], End::Eof)
                == Err(Error::OutputLimit.into())
            && Decoder::new(&Budget::new(0, 0)).step(b"", &mut [], End::Eof)
                == Err(Error::WorkLimit.into()),
    )
}

#[test]
fn kernel_boundary_vectors() {
    for n in [0, 1, 2, 4095, 4096, 4097, u32::MAX] {
        assert_eq!(verify_checkpoint(n), usize::BITS, "case {n}");
    }
}
