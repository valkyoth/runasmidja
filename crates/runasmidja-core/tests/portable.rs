//! Execute the same integer, capacity and progress checks on three targets.
#![no_std]
#![forbid(unsafe_code)]

use runasmidja_core::{
    Budget, Counts, End, Error, Generation, Offset, RunId, Status, Stream, seed,
};

#[cfg(not(test))]
#[panic_handler]
fn panic(_: &core::panic::PanicInfo<'_>) -> ! {
    loop {
        core::hint::spin_loop()
    }
}

// rust-lld binds the compiler-generated symbol. There is no global symbol override.
/// Return the executing target's pointer width only when the checks pass.
pub extern "C" fn verify_checkpoint(value: u32) -> u32 {
    if verify(value) == Ok(true) {
        usize::BITS
    } else {
        0
    }
}

fn verify(value: u32) -> Result<bool, Error> {
    let count = usize::try_from(value).map_err(|_| Error::Overflow)?;
    let wide = Offset::new(u64::from(value)).advance(1)?;
    let expected = count.checked_add(1).ok_or(Error::Overflow);
    if wide.to_index() != expected || Offset::new(u64::MAX).advance(1) != Err(Error::Overflow) {
        return Ok(false);
    }
    let id = RunId::new(value);
    let revision = Generation::new(value);
    if value == 0 {
        if id != Err(Error::ZeroId) || revision != Err(Error::ZeroId) {
            return Ok(false);
        }
    } else {
        let increment = value.checked_add(1).ok_or(Error::Overflow);
        if id?.get() != value
            || revision?.get() != value
            || id?.next().map(RunId::get) != increment
            || revision?.next().map(Generation::get) != increment
        {
            return Ok(false);
        }
    }
    let budget = Budget::seed();
    let claim = budget.reserve(count);
    if value <= seed::STATE {
        let claim = claim?;
        if claim.capacity() != value || budget.available() != seed::STATE - value {
            return Ok(false);
        }
    } else if !matches!(claim, Err(Error::StateLimit)) {
        return Ok(false);
    }
    if budget.available() != seed::STATE {
        return Ok(false);
    }
    if budget.spend(value).is_ok() != (value <= seed::FUEL)
        || budget.remaining() != seed::FUEL.checked_sub(value).unwrap_or(seed::FUEL)
    {
        return Ok(false);
    }
    let run = Budget::seed();
    let mut zero = Stream::new(&run);
    if zero.begin(1, 0, End::More)?.commit(1, 0, Status::NeedInput) != Err(Error::InvalidProgress)
        || !matches!(zero.begin(0, 0, End::Eof), Err(Error::Closed))
    {
        return Ok(false);
    }
    let mut step = Stream::new(&run);
    if step.begin(count, count, End::More).is_ok() != (count <= seed::WINDOW) {
        return Ok(false);
    }
    Ok(
        walk(count, true) == expected_walk(count, seed::INPUT, Error::InputLimit)
            && walk(count, false) == expected_walk(count, seed::OUTPUT, Error::OutputLimit),
    )
}

fn expected_walk(count: usize, limit: usize, error: Error) -> Result<usize, Error> {
    if count > limit { Err(error) } else { Ok(count) }
}

fn walk(count: usize, source: bool) -> Result<usize, Error> {
    let budget = Budget::seed();
    let mut stream = Stream::new(&budget);
    let mut left = count;
    loop {
        let size = left.min(seed::WINDOW);
        let input = if source { size } else { 0 };
        let end = if left == size { End::Eof } else { End::More };
        let status = if left == size {
            Status::Finished
        } else {
            Status::NeedInput
        };
        let actual = stream
            .begin(input, size, end)?
            .commit(input, size, status)?;
        left -= size;
        if left == 0 {
            let expected = Counts {
                consumed: if source { count } else { 0 },
                produced: count,
            };
            return if actual == expected
                && matches!(stream.begin(0, 0, End::Eof), Err(Error::Closed))
            {
                Ok(actual.produced)
            } else {
                Err(Error::InvalidProgress)
            };
        }
    }
}

#[test]
fn native_vectors() {
    for value in [
        0,
        1,
        2,
        4095,
        4096,
        4097,
        32767,
        32768,
        32769,
        65535,
        65536,
        65537,
        131071,
        131072,
        131073,
        262143,
        262144,
        262145,
        u32::MAX - 1,
        u32::MAX,
    ] {
        assert_eq!(verify_checkpoint(value), usize::BITS, "case {value}");
    }
}
