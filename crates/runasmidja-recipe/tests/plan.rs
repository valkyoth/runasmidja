//! Compile metadata using an independent client, with no payload or host grant.
#![forbid(unsafe_code)]
use runasmidja_api_model::{Code, OperationId, Recipe, Revision};
use runasmidja_core::{Budget, Error, seed};
use runasmidja_recipe::{CompileError, MAX_STEPS, Operation, Plan, Step, compile};

fn recipe() -> Result<Recipe<'static>, Code> {
    Ok(Recipe {
        operation: OperationId::parse("hex.decode")?,
        revision: Revision::FIRST,
    })
}

#[test]
fn capacities_and_work_are_shared_and_released() -> Result<(), Code> {
    for count in 1..=MAX_STEPS {
        let draft = vec![recipe()?; count];
        let bytes = (size_of::<Plan<'_>>() + count * size_of::<Step>()) as u32;
        let work = count as u32 + 1;
        for state in [bytes - 1, bytes, bytes + 1] {
            let required = work + count as u32;
            for fuel in [work - 1, work, required - 1, required, required + 1] {
                let ledger = Budget::new(state, fuel);
                {
                    let result = compile(&draft, 0, &ledger);
                    if fuel < work {
                        assert_eq!(result.err(), Some(CompileError::Limit(Error::WorkLimit)));
                        assert_eq!(ledger.remaining(), fuel - 1);
                    } else if fuel < required {
                        assert_eq!(
                            result.err(),
                            Some(CompileError::Work((fuel - work) as usize))
                        );
                        assert_eq!(ledger.remaining(), fuel - work);
                    } else if state < bytes {
                        assert_eq!(result.err(), Some(CompileError::Limit(Error::StateLimit)));
                        assert_eq!(ledger.remaining(), fuel - work);
                    } else {
                        let plan = result.map_err(|_| Code::Failed)?;
                        assert_eq!(plan.reserved_bytes(), bytes);
                        assert_eq!(ledger.available(), state - bytes);
                        assert_eq!(ledger.remaining(), fuel - work);
                        assert_eq!(plan.steps().len(), count);
                        assert!(plan.steps().iter().all(|step| step.output == 0));
                        assert_eq!(plan.execution_work(), count as u32);
                        assert_eq!(
                            compile(&draft, 0, &ledger).err(),
                            Some(if fuel - work < work {
                                CompileError::Limit(Error::WorkLimit)
                            } else {
                                CompileError::Work(0)
                            })
                        );
                    }
                }
                assert_eq!(ledger.available(), state);
            }
        }
    }
    Ok(())
}

#[test]
fn check_every_input_length_and_exact_first_impossible_step() -> Result<(), Code> {
    let drafts = [recipe()?; MAX_STEPS];
    for input in 0..=seed::INPUT {
        let budget = Budget::seed();
        let divisors = if input == 0 {
            MAX_STEPS
        } else {
            input.trailing_zeros() as usize
        };
        let valid = divisors.min(MAX_STEPS);
        if valid > 0 {
            let plan =
                compile(&drafts[..valid], input as u64, &budget).map_err(|_| Code::Failed)?;
            for (i, step) in plan.steps().iter().enumerate() {
                assert_eq!(
                    *step,
                    Step {
                        operation: Operation::DecodeHex,
                        input: input >> i,
                        output: input >> (i + 1),
                    }
                );
            }
        }
        if valid < MAX_STEPS {
            assert_eq!(
                compile(&drafts, input as u64, &budget).err(),
                Some(CompileError::Length(valid))
            );
        }
        assert_eq!(budget.available(), seed::STATE);
    }
    Ok(())
}

#[test]
fn invalid_metadata_fails_before_storage() -> Result<(), Code> {
    let run = Budget::new(0, seed::FUEL);
    assert_eq!(compile(&[], 0, &run).err(), Some(CompileError::Steps));
    assert_eq!(
        compile(&[recipe()?; MAX_STEPS + 1], 0, &run).err(),
        Some(CompileError::Steps)
    );
    for size in [32769, 1 << 32, (1 << 53) + 1, u64::MAX] {
        assert_eq!(
            compile(&[recipe()?], size, &run).err(),
            Some(CompileError::Limit(Error::InputLimit))
        );
    }
    for i in 0..MAX_STEPS {
        let mut draft = [recipe()?; MAX_STEPS];
        draft[i].revision = Revision::new(2)?;
        assert_eq!(
            compile(&draft, 0, &run).err(),
            Some(CompileError::Revision(i))
        );
        draft[i].operation = OperationId::parse("not.installed")?;
        assert_eq!(
            compile(&draft, 0, &run).err(),
            Some(CompileError::Operation(i))
        );
    }
    Ok(())
}

#[test]
fn repeated_compilation_cannot_overcommit() -> Result<(), Code> {
    let draft = [recipe()?; MAX_STEPS];
    let capacity = (size_of::<Plan<'_>>() + size_of::<Step>() * MAX_STEPS) as u32;
    let budget = Budget::new(2 * capacity, seed::FUEL);
    let first = compile(&draft, 0, &budget).map_err(|_| Code::Failed)?;
    let second = compile(&draft, 0, &budget).map_err(|_| Code::Failed)?;
    assert_eq!(
        compile(&draft, 0, &budget).err(),
        Some(CompileError::Limit(Error::StateLimit))
    );
    drop(first);
    let third = compile(&draft, 0, &budget).map_err(|_| Code::Failed)?;
    assert_eq!(budget.available(), 0);
    drop((second, third));
    assert_eq!(budget.available(), 2 * capacity);
    assert_eq!(budget.remaining(), seed::FUEL - 4 * (MAX_STEPS as u32 + 1));
    Ok(())
}
