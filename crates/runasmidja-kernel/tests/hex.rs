//! Test the strict pair grammar independently of engine staging.
#![forbid(unsafe_code)]
use runasmidja_core::{Budget, Counts, End, Error, Offset, seed};
use runasmidja_kernel::hex::{DecodeError, Decoder, ID, REVISION};

#[test]
fn all_65536_byte_pairs() {
    assert_eq!((ID, REVISION), ("hex.decode", 1));
    for first in 0..=u8::MAX {
        for second in 0..=u8::MAX {
            let source = [first, second];
            let mut out = [0x88, 0x33];
            let run = Budget::seed();
            let mut decoder = Decoder::new(&run);
            let result = decoder.step(&source, &mut out, End::Eof);
            match (
                char::from(first).to_digit(16),
                char::from(second).to_digit(16),
            ) {
                (Some(a), Some(b)) => {
                    assert_eq!(
                        result,
                        Ok(Counts {
                            consumed: 2,
                            produced: 1
                        })
                    );
                    assert_eq!(u32::from(out[0]), a * 16 + b);
                }
                (a, _) => assert_eq!(
                    result,
                    Err(DecodeError::InvalidDigit(Offset::new(u64::from(
                        a.is_some()
                    ))))
                ),
            }
            assert_eq!(out[1], 0x33);
            assert_eq!(run.remaining(), seed::FUEL - 4);
            assert_eq!(
                decoder.step(&[], &mut [], End::Eof),
                Err(Error::Closed.into())
            );
        }
    }
}

#[test]
fn pair_boundaries_and_absolute_failure_location() -> Result<(), DecodeError> {
    for chunk in 1..=16 {
        let run = Budget::seed();
        let mut decoder = Decoder::new(&run);
        let mut target = [0u8; 16];
        let source = b"000102030405060708090a0b0c0d0e0f";
        for (src, dst) in source.chunks(chunk * 2).zip(target.chunks_mut(chunk)) {
            decoder.step(src, dst, End::More)?;
        }
        let result = decoder.step(b"Af!0", &mut [0; 2], End::Eof);
        assert_eq!(result, Err(DecodeError::InvalidDigit(Offset::new(34))));
        assert_eq!(target, core::array::from_fn(|i| i as u8));
    }
    Ok(())
}

#[test]
fn reject_inconsistent_window_before_decoding() {
    let run = Budget::seed();
    for (input, end, why) in [
        (b"4".as_slice(), End::More, Error::InvalidProgress),
        (b"31", End::Eof, Error::OutputLimit),
        (&[b'F'; seed::WINDOW + 1], End::Eof, Error::WindowLimit),
    ] {
        let mut decoder = Decoder::new(&run);
        assert_eq!(decoder.step(input, &mut [], end), Err(why.into()));
        assert_eq!(
            decoder.step(b"41", &mut [0], End::Eof),
            Err(Error::Closed.into())
        );
    }
    assert_eq!(run.remaining(), seed::FUEL - 3);
}
