//! Checked progress for independent bounded input and output ports.
#![forbid(unsafe_code)]
use runasmidja_core::{
    Budget, Counts,
    End::{Eof, More},
    Error, Ports,
    Status::*,
    Stream, seed,
};

#[test]
fn joins_need_every_eof_and_independent_bounds() -> Result<(), Error> {
    let source = [(2, Eof), (3, More)];
    let dest = [1, 4];
    let report = Ports::check(source, dest, [1, 3], [0, 3], NeedInput)?;
    assert_eq!(report.consumed(), &[1, 3]);
    assert_eq!(report.produced(), &[0, 3]);
    assert_eq!(report.status(), NeedInput);
    let invalid = Err(Error::InvalidProgress);
    for (used, wrote, status) in [
        ([2, 3], [1, 4], Finished),
        ([2, 2], [1, 4], NeedInput),
        ([2, 3], [0, 3], NeedOutput),
        ([3, 0], [1, 0], NeedOutput),
        ([1, 4], [1, 0], NeedOutput),
        ([2, 3], [2, 0], NeedInput),
        ([1, 3], [0, usize::MAX], Yield),
    ] {
        assert_eq!(Ports::check(source, dest, used, wrote, status), invalid);
    }
    let final_source = [(2, Eof), (3, Eof)];
    assert!(Ports::check(final_source, dest, [2, 3], [1, 0], Finished).is_ok());
    assert_eq!(
        Ports::check(final_source, dest, [1, 3], [0, 0], Finished),
        invalid
    );
    assert_eq!(
        Ports::check(source, [0, 0], [1, 0], [0, 0], NeedOutput),
        invalid
    );
    Ok(())
}

#[test]
fn invalid_port_shapes_and_overlong_windows() {
    assert_eq!(
        Ports::check([], [1], [], [0], Yield),
        Err(Error::WindowLimit)
    );
    assert_eq!(
        Ports::check([(1, More)], [], [0], [], Yield),
        Err(Error::WindowLimit)
    );
    assert!(Ports::check([(1, More); 4], [1; 4], [0; 4], [0; 4], Yield).is_ok());
    assert_eq!(
        Ports::check([(1, More); 5], [1], [0; 5], [0], Yield),
        Err(Error::WindowLimit)
    );
    assert_eq!(
        Ports::check([(1, More)], [1; 5], [0], [0; 5], Yield),
        Err(Error::WindowLimit)
    );
    for n in [seed::WINDOW - 1, seed::WINDOW, seed::WINDOW + 1, usize::MAX] {
        assert_eq!(
            Ports::check([(n, Eof)], [0], [0], [0], Yield).is_ok(),
            n <= seed::WINDOW
        );
        assert_eq!(
            Ports::check([(0, More)], [n], [0], [0], Yield).is_ok(),
            n <= seed::WINDOW
        );
    }
}

#[test]
fn stalled_yield_costs_credit_and_preserves_pending_input() -> Result<(), Error> {
    let run = Budget::new(0, 4);
    let mut stream = Stream::new(&run);
    for remaining in (0..4).rev() {
        let p = stream.begin(12, 4, Eof)?.report(0, 0, Yield)?;
        assert_eq!(
            (p.delta, p.total, p.status),
            (Counts::default(), Counts::default(), Yield)
        );
        assert_eq!(run.remaining(), remaining);
    }
    assert_eq!(stream.begin(12, 4, Eof).err(), Some(Error::WorkLimit));
    assert_eq!(stream.begin(12, 4, Eof).err(), Some(Error::Closed));
    Ok(())
}

#[test]
fn expansion_uses_destination_credits_independently() -> Result<(), Error> {
    let budget = Budget::seed();
    let mut stream = Stream::new(&budget);
    for n in 1..=16 {
        let report = stream
            .begin(1, seed::WINDOW, More)?
            .report(1, seed::WINDOW, NeedOutput)?;
        assert_eq!(
            report.delta,
            Counts {
                consumed: 1,
                produced: seed::WINDOW
            }
        );
        assert_eq!(
            report.total,
            Counts {
                consumed: n,
                produced: n * seed::WINDOW
            }
        );
    }
    assert_eq!(stream.counts().produced, seed::OUTPUT);
    assert_eq!(stream.begin(0, 1, Eof).err(), Some(Error::OutputLimit));
    assert_eq!(stream.begin(0, 0, Eof).err(), Some(Error::Closed));
    Ok(())
}
