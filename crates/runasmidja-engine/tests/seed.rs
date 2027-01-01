//! Examples, atomic publication and budget exhaustion.
#![forbid(unsafe_code)]
use runasmidja_core::{Budget, Counts, Error, Offset, seed};
use runasmidja_engine::{DecodeError, HEX_CAPACITY, decode_hex, decode_hex_with_budget};

#[test]
fn rfc_4648_base16_and_public_example() -> Result<(), DecodeError> {
    for (hex, expected) in [
        ("", b"".as_slice()),
        ("66", b"f"),
        ("666F", b"fo"),
        ("666F6F", b"foo"),
        ("666F6F62", b"foob"),
        ("666F6F6261", b"fooba"),
        ("666F6F626172", b"foobar"),
        ("48656c6c6f", b"Hello"),
        ("00ffAE7F", b"\x00\xff\xae\x7f"),
    ] {
        let mut out = [0xcc; 16];
        let actual = decode_hex(hex.as_bytes(), &mut out)?;
        assert_eq!(
            actual,
            Counts {
                consumed: hex.len(),
                produced: expected.len()
            }
        );
        assert_eq!(&out[..actual.produced], expected);
        assert!(out[actual.produced..].iter().all(|&b| b == 0xcc));
    }
    Ok(())
}

#[test]
fn invalid_returns_first_offset_without_partial_publication() {
    use DecodeError::{InvalidDigit, MissingDigit};
    for (source, expected) in [
        ("F", MissingDigit(Offset::new(0))),
        ("0x41", InvalidDigit(Offset::new(1))),
        ("00FFG", InvalidDigit(Offset::new(4))),
        ("00FF0", MissingDigit(Offset::new(4))),
        ("00 00", InvalidDigit(Offset::new(2))),
        ("ff\n", InvalidDigit(Offset::new(2))),
        ("ff\u{0000}", InvalidDigit(Offset::new(2))),
        ("00ＡＡ", InvalidDigit(Offset::new(2))),
        ("48656c6c6", MissingDigit(Offset::new(8))),
    ] {
        let mut output = [0xbe; 8];
        assert_eq!(decode_hex(source.as_bytes(), &mut output), Err(expected));
        assert_eq!(output, [0xbe; 8]);
    }
}

#[test]
fn maximum_length_and_cross_window_errors() -> Result<(), DecodeError> {
    let mut source = [b'1'; seed::INPUT + 1];
    let mut out = [0x66; HEX_CAPACITY];
    assert_eq!(decode_hex(&source, &mut out), Err(Error::InputLimit.into()));
    for center in (seed::WINDOW..=seed::INPUT).step_by(seed::WINDOW) {
        for n in [center - 1, center, center + 1] {
            let at = n - 1;
            if n > seed::INPUT {
                continue;
            }
            if n % 2 == 1 {
                assert_eq!(
                    decode_hex(&source[..n], &mut out),
                    Err(DecodeError::MissingDigit(Offset::new(at as u64)))
                );
            }
            source[at] = 0xff;
            assert_eq!(
                decode_hex(&source[..n], &mut out),
                Err(DecodeError::InvalidDigit(Offset::new(at as u64)))
            );
            source[at] = b'1';
            assert_eq!(out, [0x66; HEX_CAPACITY]);
        }
    }
    let counts = decode_hex(&source[..seed::INPUT], &mut out)?;
    assert_eq!(
        counts,
        Counts {
            consumed: seed::INPUT,
            produced: HEX_CAPACITY
        }
    );
    assert_eq!(out, [0x11; HEX_CAPACITY]);
    Ok(())
}

#[test]
fn short_output_low_memory_and_work_exhaustion_preserve_destination() -> Result<(), DecodeError> {
    let mut out = [0x21; seed::OUTPUT + 1];
    assert_eq!(
        decode_hex(b"0001", &mut out[..1]),
        Err(Error::OutputLimit.into())
    );
    assert_eq!(
        decode_hex(b"0001", &mut out),
        Err(Error::OutputLimit.into())
    );
    let low = Budget::new(HEX_CAPACITY as u32, seed::FUEL);
    assert_eq!(
        decode_hex_with_budget(b"00", &mut out[..1], &low),
        Err(Error::StateLimit.into())
    );
    assert_eq!(low.available(), HEX_CAPACITY as u32);
    let work = 3 * HEX_CAPACITY as u32 + (seed::INPUT / seed::WINDOW) as u32;
    let input = [b'a'; seed::INPUT];
    for available in [0, 1, work - 1, work, work + 1] {
        let budget = Budget::new(seed::STATE, available);
        let result = decode_hex_with_budget(&input, &mut out[..seed::OUTPUT], &budget);
        assert_eq!(budget.available(), seed::STATE);
        if available < work {
            assert_eq!(result, Err(Error::WorkLimit.into()));
            assert!(out.iter().all(|&x| x == 0x21));
        } else {
            assert_eq!(result?.produced, HEX_CAPACITY);
            assert_eq!(budget.remaining(), available - work);
            assert!(out[..HEX_CAPACITY].iter().all(|&x| x == 0xaa));
            assert!(out[HEX_CAPACITY..].iter().all(|&x| x == 0x21));
        }
    }
    let empty = Budget::new(seed::STATE, 1);
    assert_eq!(
        decode_hex_with_budget(&[], &mut [], &empty)?,
        Counts::default()
    );
    assert_eq!(empty.remaining(), 0);
    Ok(())
}
