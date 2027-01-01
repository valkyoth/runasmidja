//! Independent, portable client. Its only dependency is the Runasmidja facade.
#![no_std]
#![forbid(unsafe_code)]
use runasmidja::api::{
    ArtifactRef, Code, Generation, Problem, Recipe, Request, RunId,
    Scalar::{Integer, Text},
};
use runasmidja::application::{EngineClient, LocalApproval, LocalEngine, Plan};

/// Exercise the local use cases using only public contracts.
pub fn local() -> Result<Plan, Problem> {
    let recipe = Recipe::from_fields(&[
        ("schema", Integer(1)),
        ("operation", Text("hex.decode")),
        ("revision", Integer(1)),
    ])?;
    if Recipe::from_fields(&recipe.fields())? != recipe {
        return Err(Code::Malformed.into());
    }
    let request = Request {
        run: RunId::new(1).map_err(|_| Code::Malformed)?,
        generation: Generation::new(2).map_err(|_| Code::Malformed)?,
        recipe,
    };
    let client = LocalEngine;
    client.validate(recipe)?;
    let plan = client.explain(recipe)?;
    let mut dst = [0_u8; 5];
    if client.run(request, None, &mut dst) != Err(Code::Denied.into()) {
        return Err(Code::Failed.into());
    }
    let approval = LocalApproval::approve(request, b"48656c6c6f");
    let result = client.run(request, Some(approval), &mut dst)?;
    if &dst != b"Hello"
        || result.counts.produced != 5
        || result.run != request.run
        || result.generation != request.generation
    {
        return Err(Code::Failed.into());
    }
    Ok(plan)
}

/// Use search commands through the facade alone. All values are public fixtures.
pub fn search() -> Result<(Recipe<'static>, runasmidja::ports::search::Request), Code> {
    use runasmidja::application::search::{find_local, saved_request};
    use runasmidja::ports::search::Query;
    let query = Query::parse("base16").map_err(|_| Code::Malformed)?;
    let installed = find_local(&query)
        .map_err(|_| Code::Failed)?
        .ok_or(Code::Operation)?;
    let fields = [
        ("schema", Integer(1)),
        ("query", Text("demo")),
        ("limit", Integer(1)),
        ("cursor", Text("0123456789abcdefghijABCDEFGHIJ-_")),
    ];
    let first = saved_request(&fields[..3]).map_err(|_| Code::Failed)?;
    let more = saved_request(&fields).map_err(|_| Code::Failed)?;
    if first.cursor().is_some()
        || more.cursor().is_none()
        || first.query() != more.query()
        || first.limit() != more.limit()
    {
        return Err(Code::Failed);
    }
    Ok((installed, more))
}

/// Preserve large ranges even if the native target cannot address the whole artifact.
pub fn range<'a>(start: &'a str, length: &'a str) -> Result<ArtifactRef<'a>, Code> {
    let input = [
        ("schema", Integer(1)),
        ("artifact", Text("sample-a")),
        ("generation", Integer(2)),
        ("offset", Text(start)),
        ("length", Text(length)),
    ];
    let span = ArtifactRef::from_fields(&input)?;
    if span.fields() != input || ArtifactRef::from_fields(&span.fields())? != span {
        return Err(Code::Failed);
    }
    Ok(span)
}
