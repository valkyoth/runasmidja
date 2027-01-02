//! Differential tests against the standard library's hexadecimal formatter.
#![forbid(unsafe_code)]
use runasmidja_core::{Budget, Counts, Error, seed};
use runasmidja_kernel::hex::{Case, Decoder, encode_window};

#[test]
fn every_byte_and_every_partition() -> Result<(), Error> {
    let source = (0..=u8::MAX).collect::<Vec<_>>();
    for case in [Case::Lower, Case::Upper] {
        let expected = source
            .iter()
            .map(|b| match case {
                Case::Lower => format!("{b:02x}"),
                Case::Upper => format!("{b:02X}"),
            })
            .collect::<String>();
        for at in 0..=source.len() {
            let budget = Budget::seed();
            let mut out = [0x73; 513];
            for (window, dest) in [(&source[..at], 0), (&source[at..], 2 * at)] {
                assert_eq!(
                    encode_window(window, &mut out[dest..], case, &budget)?,
                    Counts {
                        consumed: window.len(),
                        produced: 2 * window.len()
                    }
                );
            }
            assert_eq!(seed::FUEL - budget.remaining(), 2 + 256 + 512);
            assert_eq!(&out[..512], expected.as_bytes());
            assert_eq!(out[512], 0x73);
            let mut decoded = [0; 256];
            assert!(
                Decoder::new(&budget)
                    .step(&out[..512], &mut decoded, runasmidja_core::End::Eof)
                    .is_ok()
            );
            assert_eq!(&decoded, source.as_slice());
        }
    }
    Ok(())
}

#[test]
fn check_admission_before_first_write() {
    for size in [0usize, 1, 2, 2047, 2048, 2049] {
        for capacity in [
            (2 * size).saturating_sub(1usize),
            2 * size,
            2 * size + 1,
            seed::WINDOW + 1,
        ] {
            for credit in [3 * size, 3 * size + 1, 3 * size + 2] {
                let mut out = vec![0x73; capacity];
                let budget = Budget::new(0, credit as u32);
                let result = encode_window(&vec![0xab; size], &mut out, Case::Upper, &budget);
                let expected = if credit == 0 {
                    Err(Error::WorkLimit)
                } else if capacity > seed::WINDOW || size > seed::WINDOW / 2 {
                    Err(Error::WindowLimit)
                } else if capacity < 2 * size {
                    Err(Error::OutputLimit)
                } else if credit == 3 * size {
                    Err(Error::WorkLimit)
                } else {
                    Ok(Counts {
                        consumed: size,
                        produced: size * 2,
                    })
                };
                assert_eq!(result, expected);
                if let Ok(p) = result {
                    assert_eq!(&out[..p.produced], b"AB".repeat(size));
                    assert!(out[p.produced..].iter().all(|&b| b == 0x73));
                } else {
                    assert!(out.iter().all(|&b| b == 0x73));
                }
            }
        }
    }
}
