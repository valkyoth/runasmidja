//! Fixed-buffer kernel vectors executed natively and by check_portable_vectors.
#![no_std]
#![forbid(unsafe_code)]
use runasmidja_core::{Budget, Control, Counts, End, Error, Offset, Status, seed};
use runasmidja_kernel::bytes::{Map, map_window, text};
use runasmidja_kernel::hex::{Case, DecodeError, Decoder, Incremental, encode_window};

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
    let mut output = [0; 2];
    if map_window(b"Hi", &mut output, Map::Xor(32), &budget)?.produced != 2
        || text(&output, &budget) != Ok("hI")
        || text(&[0x80], &budget).is_ok()
    {
        return Ok(false);
    }
    let mut encoded = [0x73; 5];
    if encode_window(&[0x01, 0xaf], &mut encoded, Case::Upper, &budget)?.produced != 4
        || &encoded != b"01AFs"
        || encode_window(&[0x42], &mut [], Case::Lower, &budget) != Err(Error::OutputLimit)
        || !split(&budget)?
    {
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

fn split(budget: &Budget) -> Result<bool, DecodeError> {
    let mut decoder = Incremental::new(budget)?;
    let mut bytes = [0x73; 3];
    let a = decoder.step(b"4", &mut bytes, End::More, Control::Run(1))?;
    let b = decoder.step(b"1ff", &mut [], End::Eof, Control::Run(2))?;
    let c = decoder.step(b"1ff", &mut bytes, End::Eof, Control::Run(2))?;
    let d = decoder.step(b"f", &mut bytes[1..], End::Eof, Control::Run(1))?;
    let mut stopped = Incremental::new(budget)?;
    Ok(a.status == Status::NeedInput
        && a.delta.consumed == 1
        && b.status == Status::NeedOutput
        && b.delta == Counts::default()
        && c.status == Status::Yield
        && c.delta
            == (Counts {
                consumed: 2,
                produced: 1,
            })
        && d.status == Status::Finished
        && d.total
            == (Counts {
                consumed: 4,
                produced: 2,
            })
        && decoder.step(b"", &mut [], End::Eof, Control::Run(2)) == Err(Error::Closed.into())
        && stopped.step(b"ff", &mut bytes, End::Eof, Control::Cancel)
            == Err(Error::Cancelled.into())
        && bytes == [65, 255, 0x73]
        && budget.available() == seed::STATE)
}

#[test]
fn kernel_boundary_vectors() {
    for n in [0, 1, 2, 4095, 4096, 4097, u32::MAX] {
        assert_eq!(verify_checkpoint(n), usize::BITS, "case {n}");
    }
}
