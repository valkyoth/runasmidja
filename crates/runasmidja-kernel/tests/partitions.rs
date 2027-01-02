//! Independent numeric oracle, exhaustive partitions and full-size streams.
#![forbid(unsafe_code)]
use DecodeError::{InvalidDigit, MissingDigit};
use runasmidja_core::{Budget, Control::Run, Counts, End, Error, Offset, Status, seed};
use runasmidja_kernel::hex::{DecodeError, Incremental};

fn oracle(source: &[u8]) -> Result<Vec<u8>, DecodeError> {
    let mut result = Vec::new();
    for (i, pair) in source.chunks(2).enumerate() {
        let digit = |n: usize| {
            let at = Offset::new((2 * i + n) as u64);
            char::from(pair[n]).to_digit(16).ok_or(InvalidDigit(at))
        };
        let high = digit(0)?;
        if pair.len() != 2 {
            return Err(MissingDigit(Offset::new((i * 2) as u64)));
        }
        result.push((16 * high + digit(1)?) as u8);
    }
    Ok(result)
}

fn drive(
    source: &[u8],
    ends: &[usize],
    mut credits: impl FnMut(usize) -> (usize, usize),
) -> Result<Vec<u8>, DecodeError> {
    let run = Budget::seed();
    let mut decoder = Incremental::new(&run)?;
    let mut result = Vec::new();
    let mut cursor = 0;
    let mut calls = 0;
    for (chunk, stop) in ends.iter().copied().enumerate() {
        let end = if chunk + 1 == ends.len() {
            End::Eof
        } else {
            End::More
        };
        loop {
            let offered = &source[cursor..stop];
            let (capacity, quantum) = credits(calls);
            let mut dest = [0x73; 33];
            let old = run.remaining();
            let progress = decoder.step(offered, &mut dest[..capacity], end, Run(quantum));
            calls += 1;
            let p = match progress {
                Ok(p) => p,
                Err(error) => {
                    assert_eq!(run.available(), seed::STATE);
                    assert_eq!(
                        decoder.step(&[], &mut [], End::Eof, Run(1)),
                        Err(Error::Closed.into())
                    );
                    return Err(error);
                }
            };
            let (read, written) = (p.delta.consumed, p.delta.produced);
            assert!(read <= offered.len().min(quantum) && written <= capacity);
            assert_eq!(old - run.remaining(), (1 + read + written) as u32);
            assert!(dest[written..].iter().all(|&b| b == 0x73));
            if capacity == 0 {
                assert_eq!(read, 0);
            }
            cursor += read;
            result.extend_from_slice(&dest[..written]);
            assert_eq!(
                p.total,
                Counts {
                    consumed: cursor,
                    produced: result.len()
                }
            );
            assert_eq!(result.len(), cursor / 2);
            match p.status {
                Status::NeedInput => {
                    assert_eq!((cursor, end), (stop, End::More));
                    break;
                }
                Status::NeedOutput => {
                    assert!(cursor < stop);
                    assert_eq!(written, capacity);
                }
                Status::Yield => {
                    assert!(cursor < stop && written < capacity);
                    assert_eq!(read, quantum);
                }
                Status::Finished => {
                    assert_eq!((cursor, stop, end), (source.len(), source.len(), End::Eof));
                    assert_eq!(run.available(), seed::STATE);
                    assert_eq!(
                        decoder.step(&[], &mut [], end, Run(2)),
                        Err(Error::Closed.into())
                    );
                    assert_eq!(
                        seed::FUEL - run.remaining(),
                        (calls + source.len() + result.len()) as u32
                    );
                    return Ok(result);
                }
            }
        }
    }
    Err(Error::InvalidProgress.into())
}

#[test]
fn all_partitions_through_twelve_with_every_invalid_position() {
    for len in 1..=12 {
        let sample = &b"Ff0041aAbB09"[..len];
        for bad in 0..=len {
            let mut data = sample.to_vec();
            if bad < len {
                data[bad] = 0xff;
            }
            let expected = oracle(&data);
            for mask in 0..1 << (len - 1) {
                let mut ends: Vec<_> = (1..len).filter(|i| mask & (1 << (i - 1)) != 0).collect();
                ends.push(len);
                let actual = drive(&data, &ends, |n| (n % 3, n % 5 + 1));
                assert_eq!(actual, expected, "len={len} mask={mask} bad={bad}");
                // Deliver EOF separately, including when a nibble is pending.
                ends.push(len);
                assert_eq!(drive(&data, &ends, |_| (1, 1)), expected);
            }
        }
    }
}

#[test]
fn zero_windows_and_large_random_partitions() {
    for data in [b"".as_slice(), b"4", b"4f", b"4g"] {
        let ends = [
            0,
            0,
            data.len().min(1),
            data.len().min(1),
            data.len(),
            data.len(),
        ];
        assert_eq!(drive(data, &ends, |n| (n % 2, 1)), oracle(data));
    }
    let mut state = 0x49c1_b803u32;
    let mut pick = |limit: usize| {
        state = state.wrapping_mul(1664525).wrapping_add(1013904223);
        (state >> 8) as usize % limit
    };
    let original: Vec<u8> = (0..seed::INPUT)
        .map(|_| b"0123456789ABCDEF"[pick(16)])
        .collect();
    for n in 0..32 {
        let mut data = original.clone();
        if n % 4 == 0 {
            data.pop();
        }
        if n % 3 == 0 {
            let bad = pick(data.len());
            data[bad] = b'?';
        }
        let mut ends = vec![0];
        let mut at = 0;
        while at < data.len() {
            at = data.len().min(at + 1 + pick(seed::WINDOW));
            ends.push(at);
        }
        if n % 2 == 0 {
            ends.push(at);
        }
        assert_eq!(
            drive(&data, &ends, |_| (pick(33), 1 + pick(97))),
            oracle(&data)
        );
    }
    assert_eq!(
        drive(&original, &(1..=seed::INPUT).collect::<Vec<_>>(), |_| (
            1, 1
        )),
        oracle(&original)
    );
}
