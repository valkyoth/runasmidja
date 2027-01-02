//! Boundaries of identity, public masks and strict text.
#![forbid(unsafe_code)]
use runasmidja_core::{Budget, Error, Offset, seed};
use runasmidja_kernel::bytes::{Map, TextError, map_window, text};

#[test]
fn no_destination_mutation_before_admission() {
    for size in [0usize, 1, 2, 4095, 4096, 4097] {
        for capacity in [size.saturating_sub(1), size, size + 1] {
            for map in [Map::Copy, Map::Xor(0xa5)] {
                for fuel in [size * 2, size * 2 + 1, size * 2 + 2] {
                    let mut dest = vec![0xdb; capacity];
                    let result = map_window(
                        &vec![0xff; size],
                        &mut dest,
                        map,
                        &Budget::new(0, fuel as u32),
                    );
                    if fuel == 0 {
                        assert_eq!(result, Err(Error::WorkLimit));
                    } else if capacity > seed::WINDOW || size > seed::WINDOW {
                        assert_eq!(result, Err(Error::WindowLimit));
                    } else if capacity < size {
                        assert_eq!(result, Err(Error::OutputLimit));
                    } else if fuel == size * 2 {
                        assert_eq!(result, Err(Error::WorkLimit));
                    } else {
                        let value = if map == Map::Copy { 0xff } else { 0x5a };
                        assert_eq!(result.map(|c| (c.consumed, c.produced)), Ok((size, size)));
                        assert!(dest[..size].iter().all(|&b| b == value));
                        assert!(dest[size..].iter().all(|&b| b == 0xdb));
                        continue;
                    }
                    assert!(dest.iter().all(|&b| b == 0xdb));
                }
            }
        }
    }
}

#[test]
fn unicode_boundaries_and_resource_admission() {
    for len in [
        0,
        1,
        4095,
        4096,
        seed::INPUT - 1,
        seed::INPUT,
        seed::INPUT + 1,
    ] {
        let input = vec![b'a'; len];
        let result = text(&input, &Budget::seed());
        if len > seed::INPUT {
            assert_eq!(result, Err(TextError::Contract(Error::InputLimit)));
        } else {
            assert_eq!(result.map(str::len), Ok(len));
            assert_eq!(
                text(&input, &Budget::new(0, len as u32)),
                Err(TextError::Contract(Error::WorkLimit))
            );
        }
    }
    for code in [
        "\0",
        "\u{7f}",
        "\u{80}",
        "\u{7ff}",
        "\u{800}",
        "\u{d7ff}",
        "\u{e000}",
        "\u{10ffff}",
    ] {
        let sample = format!("x{code}");
        assert_eq!(
            text(sample.as_bytes(), &Budget::seed()),
            Ok(sample.as_str())
        );
        for cut in 2..sample.len() {
            assert_eq!(
                text(&sample.as_bytes()[..cut], &Budget::seed()),
                Err(TextError::Invalid(Offset::new(1)))
            );
        }
    }
}
