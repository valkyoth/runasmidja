//! Measure the exact peak and fuel for the same two-step approved run.
#![forbid(unsafe_code)]
use runasmidja_api_model::Code;
use runasmidja_core::{Budget, seed};
use runasmidja_linear::{Approval, Failure, Sequence, run_with};
use runasmidja_operation::CATALOGUE;

fn slot(id: &str) -> Result<usize, Code> {
    CATALOGUE
        .iter()
        .position(|row| row.id == id)
        .ok_or(Code::Operation)
}

#[test]
fn exact_live_reservations_fuel_and_repeat() -> Result<(), Failure> {
    let mut list = Sequence::new();
    list.push(0, slot("hex.encode")?, 1, 0)?;
    list.push(1, slot("hex.decode")?, 1, 0)?;
    let source = [0xab; 129];
    let grant = || Approval::approve(list.draft(), &source);
    let mut out = [0x71; 129];
    let measure = Budget::seed();
    let mut free = seed::STATE;
    run_with(grant(), &mut out, &measure, 128, |_| {
        free = free.min(measure.available());
        true
    })?;
    let peak = seed::STATE - free;
    let fuel = seed::FUEL - measure.remaining();
    assert_eq!(fuel, 3 + 129 * 6 + 5);
    assert_eq!(source, out);
    assert_eq!(measure.available(), seed::STATE);
    for state in [peak - 1, peak, peak + 1] {
        for work in [fuel - 1, fuel, fuel + 1] {
            out.fill(0x71);
            let budget = Budget::new(state, work);
            let result = run_with(grant(), &mut out, &budget, 128, |_| true);
            if state < peak || work < fuel {
                assert_eq!(result.err().map(|e| e.code), Some(Code::Limit));
                assert_eq!(out, [0x71; 129]);
            } else {
                assert_eq!(result?.counts.produced, 129);
                assert_eq!(out, source);
                assert_eq!(budget.remaining(), work - fuel);
            }
            assert_eq!(budget.available(), state);
            let old = out;
            assert!(run_with(grant(), &mut out, &budget, 128, |_| true).is_err());
            assert_eq!(out, old);
            assert_eq!(budget.available(), state);
        }
    }
    Ok(())
}

#[test]
fn partial_initialization_is_not_an_authority() -> Result<(), Code> {
    let mut list = Sequence::new();
    let xor = slot("bytes.xor")?;
    let enc = slot("hex.encode")?;
    for (index, slot, version, arg) in [
        (0, xor, 1, 0),
        (0, xor, 1, 257),
        (0, xor, 1, u32::MAX),
        (0, enc, 1, 3),
        (1, enc, 1, 1),
        (0, enc, 2, 1),
        (0, usize::MAX, 1, 0),
    ] {
        assert!(list.push(index, slot, version, arg).is_err());
        assert!(list.draft().is_empty());
    }
    for i in 0..16 {
        list.push(i, xor, 1, 256)?;
        assert_eq!(list.draft().len(), i + 1);
    }
    assert_eq!(list.push(16, xor, 1, 1), Err(Code::Range));
    Ok(())
}
