//! Preflight must agree with the real kernels, including EOF and split pairs.
#![forbid(unsafe_code)]
use runasmidja_api_model::Code;
use runasmidja_core::{Budget, Error, seed};
use runasmidja_linear::{Approval, Sequence, compile_draft, compile_with_quantum, run_with};
use runasmidja_operation::CATALOGUE;
use runasmidja_recipe::CompileError;

fn draft(ids: &[&str]) -> Result<Sequence, Code> {
    let mut list = Sequence::new();
    for (i, id) in ids.iter().enumerate() {
        let slot = CATALOGUE
            .iter()
            .position(|row| row.id == *id)
            .ok_or(Code::Operation)?;
        list.push(i, slot, 1, if *id == "bytes.xor" { 33 } else { 0 })?;
    }
    Ok(list)
}

#[test]
fn over_budget_recipes_stop_before_allocation_or_any_kernel() -> Result<(), Code> {
    for (ids, length, first) in [
        (&["text.decode", "text.encode"][..], 32768, 1),
        (&["bytes.xor"; 2], 32768, 1),
        (&["bytes.xor"; 16], 4096, 15),
        (&["bytes.xor"; 16], 4095, 15),
    ] {
        let list = draft(ids)?;
        let steps = list.draft();
        let metadata = 1 + steps.len() as u32;
        // Zero state proves work validation precedes even allocating the plan.
        let empty = Budget::new(0, seed::FUEL);
        assert_eq!(
            compile_draft(steps, length, &empty).err(),
            Some(CompileError::Work(first))
        );
        assert_eq!(seed::FUEL - empty.remaining(), metadata);
        let budget = Budget::seed();
        let mut calls = 0;
        // Invalid UTF-8 would fail in step zero if execution had started.
        let input = vec![0xff; length as usize];
        let mut out = vec![0x73; input.len()];
        let result = run_with(
            Approval::approve(steps, &input),
            &mut out,
            &budget,
            seed::WINDOW,
            |_| {
                calls += 1;
                true
            },
        );
        let error = result.err().ok_or(Code::Failed)?;
        assert_eq!(
            (error.code, error.step, error.offset),
            (Code::Limit, Some(first), None)
        );
        assert_eq!(calls, 0);
        assert!(out.iter().all(|&b| b == 0x73));
        assert_eq!(
            (budget.available(), budget.remaining()),
            (seed::STATE, seed::FUEL - metadata)
        );
    }
    Ok(())
}

#[test]
fn predicted_cost_equals_actual_debits_for_every_operation() -> Result<(), Code> {
    for (ids, lengths) in [
        (&["hex.decode"][..], &[0, 2, 4094, 4096, 4098, 32768][..]),
        (&["hex.encode"], &[0, 1, 2047, 2048, 2049, 32768]),
        (
            &["text.decode", "text.encode"],
            &[0, 1, 4095, 4096, 4097, 26210],
        ),
        (&["bytes.xor"; 16], &[0, 1, 4000, 4094]),
        (
            &[
                "hex.encode",
                "hex.decode",
                "text.decode",
                "text.encode",
                "bytes.xor",
            ],
            &[0, 1, 17, 4097],
        ),
    ] {
        let list = draft(ids)?;
        let steps = list.draft();
        for &n in lengths {
            let input = vec![b'a'; n];
            for quantum in [1, 3, 2047, 2048, 2049, 4095, 4096] {
                let ledger = Budget::seed();
                let prediction = compile_with_quantum(steps, n as u64, &ledger, quantum);
                let mut out = vec![0x73; seed::OUTPUT];
                let budget = Budget::seed();
                let mut started = false;
                let run = run_with(
                    Approval::approve(steps, &input),
                    &mut out,
                    &budget,
                    quantum,
                    |_| {
                        started = true;
                        true
                    },
                );
                match prediction {
                    Ok(plan) => {
                        assert_eq!(run.map_err(|e| e.code)?.counts.produced, plan.output_len());
                        assert_eq!(
                            ledger.remaining() - budget.remaining(),
                            plan.execution_work()
                        );
                        assert!(started);
                    }
                    Err(CompileError::Work(index)) => {
                        assert!(!started);
                        assert_eq!(
                            run.err().map(|e| (e.code, e.step)),
                            Some((Code::Limit, Some(index)))
                        );
                    }
                    _ => return Err(Code::Failed),
                }
            }
        }
    }
    Ok(())
}

#[test]
fn stricter_ledger_includes_metadata_and_empty_windows() -> Result<(), Code> {
    let list = draft(&["text.decode", "text.encode"])?;
    for quantum in [0, seed::WINDOW + 1, usize::MAX] {
        assert_eq!(
            compile_with_quantum(list.draft(), 0, &Budget::seed(), quantum).err(),
            Some(CompileError::Limit(Error::WindowLimit))
        );
    }
    for fuel in [5, 6, 7] {
        let ledger = Budget::new(seed::STATE, fuel);
        let result = compile_draft(list.draft(), 0, &ledger);
        if fuel < 6 {
            assert_eq!(result.err(), Some(CompileError::Work(1)));
        } else {
            assert_eq!(result.map_err(|_| Code::Failed)?.execution_work(), 3);
        }
        assert_eq!(ledger.remaining(), fuel - 3);
    }
    Ok(())
}
