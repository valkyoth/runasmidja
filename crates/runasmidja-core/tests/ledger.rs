//! Admission, terminal transitions and conserved resources.
#![forbid(unsafe_code)]
use runasmidja_core::{
    Budget, Counts, End, Error, Generation, Offset, RunId, Status, Stream, ValueKind, seed,
};

#[test]
fn fixed_profile_and_positions() -> Result<(), Error> {
    assert_eq!(
        (seed::INPUT, seed::OUTPUT, seed::WINDOW),
        (32768, 65536, 4096)
    );
    assert_eq!(
        (seed::STATE, seed::FUEL, seed::DEADLINE_MS),
        (262144, 131072, 2000)
    );
    assert_ne!(ValueKind::Bytes, ValueKind::Utf8);
    assert_eq!(Offset::default().get(), 0);
    assert_eq!(Offset::new(u64::MAX - 1).advance(1)?.get(), u64::MAX);
    assert_eq!(Offset::new(1).advance(u64::MAX), Err(Error::Overflow));
    assert_eq!(
        Offset::new(1 << 32).to_index(),
        usize::try_from(1u64 << 32).map_err(|_| Error::Overflow)
    );
    for n in 1..=4096 {
        assert_eq!(RunId::new(n)?.next()?.get(), n + 1);
        assert_eq!(Generation::new(n)?.next()?.get(), n + 1);
    }
    Ok(())
}

#[test]
fn claims_are_conserved_even_on_early_return() -> Result<(), Error> {
    fn fail(run: &Budget) -> Result<(), Error> {
        let _scratch = run.reserve(3)?;
        run.spend(2)?;
        Err(Error::InvalidProgress)
    }
    let budget = Budget::new(10, 5);
    let a = budget.reserve(4)?;
    let b = budget.reserve(6)?;
    assert_eq!(budget.available(), 0);
    assert!(matches!(budget.reserve(1), Err(Error::StateLimit)));
    drop(a);
    assert_eq!(fail(&budget), Err(Error::InvalidProgress));
    assert_eq!((budget.available(), budget.remaining()), (4, 3));
    drop(b);
    assert_eq!(budget.available(), 10);
    core::mem::forget(budget.reserve(7)?);
    assert_eq!(budget.available(), 3);
    assert!(matches!(budget.reserve(usize::MAX), Err(Error::StateLimit)));
    assert_eq!(budget.spend(4), Err(Error::WorkLimit));
    assert_eq!(budget.remaining(), 3);
    Ok(())
}

#[test]
fn extremes_and_zero_credit() -> Result<(), Error> {
    let zero = Budget::new(0, 0);
    assert_eq!(zero.reserve(0)?.capacity(), 0);
    assert!(matches!(zero.reserve(1), Err(Error::StateLimit)));
    zero.spend(0)?;
    assert_eq!(zero.spend(1), Err(Error::WorkLimit));
    let mut stream = Stream::new(&zero);
    assert!(matches!(
        stream.begin(0, 0, End::Eof),
        Err(Error::WorkLimit)
    ));
    assert!(matches!(stream.begin(0, 0, End::Eof), Err(Error::Closed)));
    let max = Budget::new(u32::MAX, u32::MAX);
    drop(max.reserve(u32::MAX as usize)?);
    assert_eq!(max.available(), u32::MAX);
    max.spend(u32::MAX)?;
    assert_eq!(max.remaining(), 0);
    Ok(())
}

#[test]
fn explicit_eof_and_unread_suffix() -> Result<(), Error> {
    let run = Budget::seed();
    let mut stream = Stream::new(&run);
    stream
        .begin(0, 0, End::More)?
        .commit(0, 0, Status::NeedInput)?;
    stream
        .begin(5, 1, End::More)?
        .commit(2, 1, Status::NeedOutput)?;
    stream
        .begin(4, 0, End::Eof)?
        .commit(0, 0, Status::NeedOutput)?;
    stream
        .begin(4, 1, End::Eof)?
        .commit(2, 1, Status::NeedOutput)?;
    stream
        .begin(2, 1, End::Eof)?
        .commit(2, 1, Status::Finished)?;
    assert_eq!(
        stream.counts(),
        Counts {
            consumed: 6,
            produced: 3
        }
    );
    assert_eq!(run.remaining(), seed::FUEL - 5);
    assert!(matches!(stream.begin(0, 0, End::Eof), Err(Error::Closed)));
    Ok(())
}

#[test]
fn cannot_retract_eof_forget_input_or_extend_final_window() -> Result<(), Error> {
    let run = Budget::seed();
    for (first, next, length) in [
        (End::More, End::More, 1),
        (End::More, End::Eof, 0),
        (End::Eof, End::More, 2),
        (End::Eof, End::Eof, 3),
        (End::Eof, End::Eof, 1),
    ] {
        let mut stream = Stream::new(&run);
        stream
            .begin(4, 1, first)?
            .commit(2, 1, Status::NeedOutput)?;
        assert!(matches!(
            stream.begin(length, 1, next),
            Err(Error::InvalidProgress)
        ));
        assert!(matches!(stream.begin(2, 1, End::Eof), Err(Error::Closed)));
    }
    Ok(())
}

#[test]
fn invalid_counts_and_statuses_fail_once() -> Result<(), Error> {
    let budget = Budget::seed();
    for (consumed, produced, end, status) in [
        (usize::MAX, 0, End::More, Status::NeedInput),
        (0, usize::MAX, End::More, Status::NeedOutput),
        (2, 1, End::More, Status::Finished),
        (1, 1, End::Eof, Status::Finished),
        (2, 1, End::Eof, Status::NeedInput),
        (1, 1, End::More, Status::NeedInput),
        (1, 0, End::Eof, Status::NeedOutput),
    ] {
        let mut stream = Stream::new(&budget);
        assert_eq!(
            stream.begin(2, 1, end)?.commit(consumed, produced, status),
            Err(Error::InvalidProgress)
        );
        assert_eq!(stream.counts(), Counts::default());
        assert!(matches!(stream.begin(0, 0, End::Eof), Err(Error::Closed)));
    }
    for (i, o) in [(0, usize::MAX), (usize::MAX, 1)] {
        let mut stream = Stream::new(&budget);
        assert!(matches!(
            stream.begin(i, o, End::More),
            Err(Error::WindowLimit)
        ));
        assert!(matches!(stream.begin(0, 0, End::Eof), Err(Error::Closed)));
    }
    Ok(())
}

#[test]
fn exhaustive_small_window_state_table() -> Result<(), Error> {
    for end in [End::More, End::Eof] {
        for status in [
            Status::NeedInput,
            Status::NeedOutput,
            Status::Yield,
            Status::Finished,
        ] {
            for input in 0..=4 {
                for output in 0..=4 {
                    for read in 0..=input + 1 {
                        for wrote in 0..=output + 1 {
                            let run = Budget::new(1, 1);
                            let mut stream = Stream::new(&run);
                            let valid = read <= input
                                && wrote <= output
                                && (read == 0 || output != 0)
                                && ((read == input
                                    && matches!(
                                        (end, status),
                                        (End::Eof, Status::Finished)
                                            | (End::More, Status::NeedInput)
                                    ))
                                    || (wrote == output && status == Status::NeedOutput)
                                    || status == Status::Yield);
                            let actual = stream
                                .begin(input, output, end)?
                                .commit(read, wrote, status);
                            let expected = if valid {
                                Ok(Counts {
                                    consumed: read,
                                    produced: wrote,
                                })
                            } else {
                                Err(Error::InvalidProgress)
                            };
                            assert_eq!(actual, expected);
                            assert_eq!(run.remaining(), 0);
                            let can_retry = valid && status != Status::Finished;
                            let err = if can_retry {
                                Error::WorkLimit
                            } else {
                                Error::Closed
                            };
                            assert_eq!(stream.begin(0, 0, End::Eof).err(), Some(err));
                        }
                    }
                }
            }
        }
    }
    Ok(())
}

#[test]
fn abandonment_and_stalls_consume_shared_fuel() -> Result<(), Error> {
    let budget = Budget::new(0, 4);
    let mut a = Stream::new(&budget);
    let mut b = Stream::new(&budget);
    {
        let _unused = a.begin(1, 1, End::Eof)?;
    }
    assert!(matches!(a.begin(0, 0, End::Eof), Err(Error::Closed)));
    for _ in 0..3 {
        b.begin(1, 0, End::Eof)?.commit(0, 0, Status::NeedOutput)?;
    }
    assert!(matches!(b.begin(1, 0, End::Eof), Err(Error::WorkLimit)));
    assert_eq!(budget.remaining(), 0);
    assert_eq!(b.counts(), Counts::default());
    Ok(())
}
