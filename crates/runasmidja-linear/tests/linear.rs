//! Public run contract across every kernel and stop point.
#![forbid(unsafe_code)]
use runasmidja_api_model::{
    Code, OperationId, Recipe, Revision,
    Scalar::{Integer, Text},
};
use runasmidja_core::{Budget, Offset, ValueKind, seed};
use runasmidja_linear::{Approval, Checkpoint, Draft, Failure, MAX_STEPS, run, run_with};

fn step(id: &'static str) -> Result<Draft<'static>, Code> {
    Ok(Draft {
        recipe: Recipe {
            operation: OperationId::parse(id)?,
            revision: Revision::FIRST,
        },
        argument: None,
    })
}

fn xor(mask: u32) -> Result<Draft<'static>, Code> {
    Ok(Draft {
        argument: Some(("mask", Integer(mask))),
        ..step("bytes.xor")?
    })
}

fn upper() -> Result<Draft<'static>, Code> {
    Ok(Draft {
        argument: Some(("case", Text("upper"))),
        ..step("hex.encode")?
    })
}

fn check(
    draft: &[Draft<'_>],
    input: &[u8],
    expected: &[u8],
    kind: ValueKind,
) -> Result<(), Failure> {
    for quantum in [1, 2, 3, 7, 31, 255, 256, 2047, 2048, 2049, 4095, 4096] {
        let run = Budget::seed();
        let mut output = vec![0xdb; expected.len() + 1];
        let result = run_with(
            Approval::approve(draft, input),
            &mut output,
            &run,
            quantum,
            |_| true,
        )?;
        assert_eq!(result.kind, kind);
        assert_eq!(result.steps, draft.len());
        assert_eq!(
            (result.counts.consumed, result.counts.produced),
            (input.len(), expected.len())
        );
        assert_eq!(output.last(), Some(&0xdb));
        assert_eq!(&output[..expected.len()], expected);
        assert_eq!(run.available(), seed::STATE);
    }
    Ok(())
}

#[test]
fn shared_frozen_cases() -> Result<(), Failure> {
    let d = step("hex.decode")?;
    let t = step("text.decode")?;
    let b = step("text.encode")?;
    let e = step("hex.encode")?;
    check(&[d, t], b"48656C6c6F", b"Hello", ValueKind::Utf8)?;
    check(
        &[d, t, b, xor(32)?, upper()?],
        b"48656C6c6F",
        b"68454C4C4F",
        ValueKind::Bytes,
    )?;
    check(
        &[e, d, t, b],
        b"\0\xef\xbb\xbf\xc3\xa9",
        b"\0\xef\xbb\xbf\xc3\xa9",
        ValueKind::Bytes,
    )?;
    check(&[e, d, xor(3)?, t], b"", b"", ValueKind::Utf8)?;
    check(&[d, d, d], b"33343331", b"A", ValueKind::Bytes)?;
    let unicode = "𐍈Γøa\u{301}".repeat(800);
    check(
        &[t, b, t],
        unicode.as_bytes(),
        unicode.as_bytes(),
        ValueKind::Utf8,
    )?;
    let mut large = vec![b'a'; 4095];
    large.extend_from_slice("🦀".as_bytes());
    check(&[e, d, t], &large, &large, ValueKind::Utf8)?;
    Ok(())
}

#[test]
fn mask_is_one_public_byte_for_every_input() -> Result<(), Failure> {
    let source = (0..=u8::MAX).collect::<Vec<_>>();
    for mask in 0..=255 {
        let op = xor(mask)?;
        let mut output = [0; 256];
        run(Approval::approve(&[op], &source), &mut output)?;
        for (&b, &actual) in source.iter().zip(&output) {
            assert_eq!(
                u32::from(actual),
                (u32::from(b) | mask) & !(u32::from(b) & mask)
            );
        }
        run(Approval::approve(&[op, op], &source), &mut output)?;
        assert_eq!(&output, source.as_slice());
    }
    Ok(())
}

#[test]
fn invalid_metadata_stops_before_execution_and_storage() -> Result<(), Failure> {
    let d = step("hex.decode")?;
    let t = step("text.decode")?;
    let b = step("text.encode")?;
    let e = step("hex.encode")?;
    for (draft, code, at, size) in [
        (vec![d, b], Code::Type, 1, 2),
        (vec![b], Code::Type, 0, 2),
        (vec![t, t], Code::Type, 1, 0),
        (vec![t, d], Code::Type, 1, 2),
        (vec![d, t, e], Code::Type, 2, 4),
        (vec![e, d], Code::Range, 1, 16385),
        (vec![d, d], Code::Range, 1, 2),
        (vec![d], Code::Range, 0, 3),
        (vec![d, xor(256)?], Code::Malformed, 1, 2),
        (vec![step("bytes.xor")?], Code::Malformed, 0, 2),
        (vec![step("bad.id")?], Code::Operation, 0, 0),
        (
            vec![Draft {
                recipe: Recipe {
                    revision: Revision::new(2)?,
                    ..d.recipe
                },
                ..d
            }],
            Code::Revision,
            0,
            2,
        ),
    ] {
        let mut output = [0x73; 5];
        let mut calls = 0;
        let err = run_with(
            Approval::approve(&draft, &vec![0xff; size]),
            &mut output,
            &Budget::new(0, 100),
            1,
            |_| {
                calls += 1;
                true
            },
        )
        .err();
        assert_eq!(
            err,
            Some(Failure {
                code,
                step: Some(at),
                offset: None
            })
        );
        assert_eq!(calls, 0);
        assert_eq!(output, [0x73; 5]);
    }
    Ok(())
}

#[test]
fn failure_reports_the_first_bad_step_and_its_own_byte_index() -> Result<(), Failure> {
    let d = step("hex.decode")?;
    let t = step("text.decode")?;
    let b = step("text.encode")?;
    for (draft, input, code, index, offset) in [
        (vec![d, t, b], &b"41F09080"[..], Code::InvalidUtf8, 1, 1),
        (vec![d, t, b], b"0g", Code::InvalidDigit, 0, 1),
        (vec![d, d, t], b"34313267", Code::InvalidDigit, 1, 3),
        (vec![t, b], b"\xc0\x80", Code::InvalidUtf8, 0, 0),
        (vec![t, b], b"a\xed\xa0\x80", Code::InvalidUtf8, 0, 1),
        (vec![t, b], b"ab\xf4\x90\x80\x80", Code::InvalidUtf8, 0, 2),
    ] {
        for quantum in 1..=12 {
            let mut out = [0x73; 8];
            let mut calls = vec![];
            let budget = Budget::seed();
            let result = run_with(
                Approval::approve(&draft, input),
                &mut out,
                &budget,
                quantum,
                |p| {
                    calls.push(p);
                    true
                },
            );
            assert_eq!(
                result.err(),
                Some(Failure {
                    code,
                    step: Some(index),
                    offset: Some(Offset::new(offset))
                })
            );
            assert_eq!(out, [0x73; 8]);
            assert_eq!(budget.available(), seed::STATE);
            assert!(
                calls
                    .iter()
                    .all(|p| matches!(p,Checkpoint::Window(i,_) if *i<=index))
            );
        }
    }
    Ok(())
}

#[test]
fn cancel_at_all_windows_including_before_commit() -> Result<(), Failure> {
    let draft = [
        step("hex.decode")?,
        step("text.decode")?,
        step("text.encode")?,
        xor(32)?,
        upper()?,
    ];
    let input = b"4869";
    let mut output = [0; 4];
    let mut seen = vec![];
    run_with(
        Approval::approve(&draft, input),
        &mut output,
        &Budget::seed(),
        1,
        |p| {
            seen.push(p);
            true
        },
    )?;
    assert_eq!(&output, b"6849");
    assert_eq!(seen.last(), Some(&Checkpoint::Publish));
    assert_eq!(seen.len(), 13);
    for (stop, &point) in seen.iter().enumerate() {
        let budget = Budget::seed();
        let mut actual = vec![];
        output.fill(0x73);
        let err = run_with(
            Approval::approve(&draft, input),
            &mut output,
            &budget,
            1,
            |p| {
                actual.push(p);
                actual.len() <= stop
            },
        )
        .err()
        .ok_or(Code::Failed)?;
        assert_eq!(err.code, Code::Cancelled);
        assert_eq!(
            err.step,
            match point {
                Checkpoint::Publish => None,
                Checkpoint::Window(i, _) => Some(i),
            }
        );
        assert_eq!(actual, seen[..=stop]);
        assert_eq!(output, [0x73; 4]);
        assert_eq!(budget.available(), seed::STATE);
    }
    Ok(())
}

#[test]
fn all_limits_and_large_expansion() -> Result<(), Failure> {
    let source = vec![0xab; seed::INPUT];
    let mut output = vec![0xdb; seed::OUTPUT];
    let enc = [upper()?];
    let apply = || Approval::approve(&enc, &source);
    let ok = run(apply(), &mut output)?;
    assert_eq!(ok.counts.produced, seed::OUTPUT);
    assert_eq!(output, b"AB".repeat(seed::INPUT));
    output.fill(0xdb);
    for quantum in [0, seed::WINDOW + 1, usize::MAX] {
        assert_eq!(
            run_with(apply(), &mut output, &Budget::seed(), quantum, |_| true).err(),
            Some(Code::Limit.into())
        );
    }
    assert_eq!(
        run(apply(), &mut output[1..]).err(),
        Some(Code::Limit.into())
    );
    assert_eq!(
        run(
            Approval::approve(&enc, &vec![0; seed::INPUT + 1]),
            &mut output
        )
        .err(),
        Some(Code::Limit.into())
    );
    let over = [xor(1)?; MAX_STEPS];
    let err = run(Approval::approve(&over, &source), &mut output)
        .err()
        .ok_or(Code::Failed)?;
    assert_eq!((err.code, err.step), (Code::Limit, Some(1)));
    assert!(output.iter().all(|&b| b == 0xdb));
    for size in [0, seed::STATE + 1] {
        let small = Budget::new(size, seed::FUEL);
        assert_eq!(
            run_with(apply(), &mut output, &small, 4096, |_| true).err(),
            Some(Code::Limit.into())
        );
        assert_eq!(small.available(), size);
    }
    for count in [0, MAX_STEPS + 1] {
        assert_eq!(
            run(Approval::approve(&vec![upper()?; count], b""), &mut output).err(),
            Some(Code::Malformed.into())
        );
    }
    let full = [xor(0)?; MAX_STEPS];
    let done = run(Approval::approve(&full, b"abc"), &mut output)?;
    assert_eq!(done.steps, MAX_STEPS);
    assert_eq!(&output[..3], b"abc");
    Ok(())
}
