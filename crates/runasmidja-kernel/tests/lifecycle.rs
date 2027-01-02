//! Admission, terminal paths and reuse of the exact state reservation.
#![forbid(unsafe_code)]
use runasmidja_core::{
    Budget,
    Control::{Cancel, Run},
    End::{Eof, More},
    Error, Status, seed,
};
use runasmidja_kernel::hex::{DecodeError, Incremental};

const STATE: u32 = size_of::<Incremental<'_>>() as u32;

fn closed(decoder: &mut Incremental<'_>) {
    for command in [Cancel, Run(1)] {
        let mut dest = [0x73];
        assert_eq!(
            decoder.step(b"42", &mut dest, Eof, command),
            Err(Error::Closed.into())
        );
        assert_eq!(dest, [0x73]);
    }
}

#[test]
fn reserve_carry_before_use_and_return_it_once() -> Result<(), DecodeError> {
    let short = Budget::new(STATE - 1, 100);
    assert!(matches!(Incremental::new(&short), Err(Error::StateLimit)));
    assert_eq!(short.available(), STATE - 1);
    for bytes in [STATE, STATE + 1] {
        let budget = Budget::new(bytes, 100);
        for finish in [false, true] {
            let mut first = Incremental::new(&budget)?;
            assert_eq!(budget.available(), bytes - STATE);
            assert!(matches!(Incremental::new(&budget), Err(Error::StateLimit)));
            let mut staged = [0; 1];
            assert_eq!(
                first.step(b"4", &mut staged, More, Run(1))?.status,
                Status::NeedInput
            );
            assert_eq!(budget.available(), bytes - STATE);
            if finish {
                assert_eq!(
                    first.step(b"2", &mut staged, Eof, Run(1))?.status,
                    Status::Finished
                );
                assert_eq!(staged, [0x42]);
                assert_eq!(budget.available(), bytes);
                closed(&mut first);
            }
            drop(first);
            assert_eq!(budget.available(), bytes);
        }
    }
    Ok(())
}

#[test]
fn cancel_at_every_boundary_never_reads_or_publishes() -> Result<(), DecodeError> {
    for previous in [
        None,
        Some(Status::NeedInput),
        Some(Status::NeedOutput),
        Some(Status::Yield),
    ] {
        let budget = Budget::new(STATE, 100);
        let mut decoder = Incremental::new(&budget)?;
        let mut dest = [0x73; 2];
        if let Some(expected) = previous {
            let p = decoder.step(b"4", &mut dest, More, Run(1))?;
            assert_eq!(p.status, Status::NeedInput);
            let actual = match expected {
                Status::NeedOutput => decoder.step(b"200", &mut [], Eof, Run(2))?,
                Status::Yield => decoder.step(b"200", &mut dest, Eof, Run(2))?,
                _ => p,
            };
            assert_eq!(actual.status, expected);
        }
        let left = budget.remaining();
        let old = dest;
        assert_eq!(
            decoder.step(b"?", &mut dest, More, Cancel),
            Err(Error::Cancelled.into())
        );
        assert_eq!(dest, old);
        closed(&mut decoder);
        assert_eq!((budget.available(), budget.remaining()), (STATE, left));
    }
    Ok(())
}

#[test]
fn eof_is_sticky_until_the_last_unread_byte() -> Result<(), DecodeError> {
    for (suffix, end) in [(b"".as_slice(), Eof), (b"2", More), (b"200", Eof)] {
        let budget = Budget::new(STATE, 10);
        let mut decoder = Incremental::new(&budget)?;
        let mut dest = [0x73; 2];
        assert_eq!(
            decoder.step(b"42", &mut dest, Eof, Run(1))?.status,
            Status::Yield
        );
        assert_eq!(
            decoder.step(suffix, &mut dest, end, Run(4)),
            Err(Error::InvalidProgress.into())
        );
        assert_eq!(dest, [0x73; 2]);
        closed(&mut decoder);
        assert_eq!(budget.available(), STATE);
    }
    Ok(())
}

#[test]
fn invalid_command_or_window_drops_state_before_writing() -> Result<(), DecodeError> {
    for (size, capacity, quantum) in [
        (2, 1, 0),
        (2, 1, seed::WINDOW + 1),
        (2, 1, usize::MAX),
        (seed::WINDOW + 1, 1, 1),
        (2, seed::WINDOW + 1, 1),
    ] {
        let budget = Budget::new(STATE, 10);
        let mut decoder = Incremental::new(&budget)?;
        let mut dest = vec![0x73; capacity];
        assert_eq!(
            decoder.step(&vec![b'f'; size], &mut dest, Eof, Run(quantum)),
            Err(Error::WindowLimit.into())
        );
        assert!(dest.iter().all(|&b| b == 0x73));
        closed(&mut decoder);
        assert_eq!((budget.available(), budget.remaining()), (STATE, 9));
    }
    Ok(())
}

#[test]
fn zero_progress_and_partial_pairs_exhaust_one_budget() -> Result<(), DecodeError> {
    let budget = Budget::new(STATE, 5);
    let mut decoder = Incremental::new(&budget)?;
    let mut dest = [0x73];
    assert_eq!(
        decoder.step(b"4", &mut dest, More, Run(1))?.status,
        Status::NeedInput
    );
    for remaining in (0..3).rev() {
        let p = decoder.step(b"2", &mut [], Eof, Run(1))?;
        assert_eq!(p.status, Status::NeedOutput);
        assert_eq!((p.delta.consumed, p.delta.produced), (0, 0));
        assert_eq!(budget.remaining(), remaining);
    }
    assert_eq!(
        decoder.step(b"2", &mut dest, Eof, Run(1)),
        Err(Error::WorkLimit.into())
    );
    assert_eq!(dest, [0x73]);
    closed(&mut decoder);
    assert_eq!(budget.available(), STATE);
    Ok(())
}
