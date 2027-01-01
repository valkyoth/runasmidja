//! No ambient authority or provider messages.
#![forbid(unsafe_code)]
use runasmidja_api_model::{Code, Offset, OperationId, Problem, Receipt, Request, Revision};
use runasmidja_application::{EngineClient, LocalApproval, LocalEngine, hex_request};

fn denied(result: Result<Receipt, Problem>, code: Code) {
    assert_eq!(result, Err(Problem { code, offset: None }));
}

#[test]
fn inspect_validate_and_approve_are_separate() -> Result<(), Problem> {
    let request = hex_request(7, 5)?;
    let capabilities = LocalEngine.capabilities()?;
    assert_eq!(capabilities.schema, 1);
    assert_eq!(capabilities.operation, request.recipe);
    assert_eq!(capabilities.input_limit, 32768);
    assert_eq!(capabilities.output_limit, 16384);
    assert_eq!(capabilities.deadline_ms, 2000);
    LocalEngine.validate(request.recipe)?;
    let plan = LocalEngine.explain(request.recipe)?;
    assert!(!plan.upload && !plan.persist);
    assert_eq!(plan.capabilities, capabilities);
    let mut out = [0x88; 8];
    denied(LocalEngine.run(request, None, &mut out), Code::Denied);
    assert_eq!(out, [0x88; 8]);
    let grant = LocalApproval::approve(request, b"48656c6c6f");
    let result = LocalEngine.run(request, Some(grant), &mut out)?;
    assert_eq!(result.run.get(), 7);
    assert_eq!(result.generation.get(), 5);
    assert_eq!((result.counts.consumed, result.counts.produced), (10, 5));
    assert_eq!(out, *b"Hello\x88\x88\x88");
    Ok(())
}

#[test]
fn altered_job_never_inherits_a_grant() -> Result<(), Problem> {
    assert_eq!(hex_request(0, 1), Err(Code::Malformed.into()));
    assert_eq!(hex_request(1, 0), Err(Code::Malformed.into()));
    let first = hex_request(1, 1)?;
    let mut output = [0xab; 4];
    let mut future = first;
    future.recipe.revision = Revision::new(2)?;
    let mut unsupported = first;
    unsupported.recipe.operation = OperationId::parse("hidden.send")?;
    for wrong in [hex_request(2, 1)?, hex_request(1, 2)?, future, unsupported] {
        let grant = LocalApproval::approve(first, b"ff");
        denied(
            LocalEngine.run(wrong, Some(grant), &mut output),
            Code::Denied,
        );
        assert_eq!(output, [0xab; 4]);
    }
    for (request, why) in [(future, Code::Revision), (unsupported, Code::Operation)] {
        assert_eq!(LocalEngine.validate(request.recipe), Err(why.into()));
        assert_eq!(LocalEngine.explain(request.recipe), Err(why.into()));
        let grant = LocalApproval::approve(request, b"zz");
        denied(LocalEngine.run(request, Some(grant), &mut output), why);
        assert_eq!(output, [0xab; 4]);
    }
    Ok(())
}

#[test]
fn bounded_structured_diagnostics() -> Result<(), Problem> {
    let request: Request<'_> = hex_request(u32::MAX, u32::MAX)?;
    let mut dst = [1u8; 4];
    for (src, code, pos) in [
        (b"41ffY".as_slice(), Code::InvalidDigit, Some(4)),
        (b"41d", Code::MissingDigit, Some(2)),
        (b"1234567890", Code::Limit, None),
        (&[0; 32769], Code::Limit, None),
    ] {
        let grant = LocalApproval::approve(request, src);
        assert_eq!(
            LocalEngine.run(request, Some(grant), &mut dst),
            Err(Problem {
                code,
                offset: pos.map(Offset::new)
            })
        );
        assert_eq!(dst, [1u8; 4]);
    }
    assert_eq!(Code::InvalidDigit.token(), "invalid_digit");
    assert_eq!(Code::MissingDigit.token(), "missing_digit");
    assert_eq!(Code::Denied.token(), "approval_required");
    Ok(())
}
