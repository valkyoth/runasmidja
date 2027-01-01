//! Native fixture driver. Stdin contains only public synthetic decimal pairs.
#![forbid(unsafe_code)]

use independent_client::{local, range, search};
use runasmidja::api::{Code, Problem, Scalar::Text};
use std::io::{self, Read};

fn main() -> Result<(), Problem> {
    use runasmidja::ports::secrets::{Purpose, SecretRef};
    let hidden = SecretRef::new(102_939, Purpose::RegistryRead, 97).map_err(|_| Code::Failed)?;
    if format!("{hidden:?}") != "SecretRef(..)" {
        return Err(Code::Failed.into());
    }
    let plan = local()?;
    let caps = plan.capabilities;
    println!(
        "{} {} {} {} {} {} {} {}",
        caps.schema,
        caps.operation.operation.as_str(),
        caps.operation.revision.get(),
        plan.upload,
        plan.persist,
        caps.input_limit,
        caps.output_limit,
        caps.deadline_ms
    );
    let (installed, more) = search()?;
    let cursor = more.cursor().ok_or(Code::Failed)?;
    println!(
        "base16 {} {} {} {} {}",
        installed.operation.as_str(),
        installed.revision.get(),
        more.query().as_str(),
        more.limit(),
        std::str::from_utf8(cursor.as_bytes()).map_err(|_| Code::Malformed)?
    );
    use runasmidja::ports::search::Capabilities;
    for profile in [Capabilities::CurrentById, Capabilities::EventualRanked] {
        println!(
            "{} {} {} {}",
            profile.ranking(),
            profile.freshness(),
            profile.syntax(),
            profile.typo_tolerance()
        );
    }
    let mut control = String::new();
    io::stdin()
        .take(2049)
        .read_to_string(&mut control)
        .map_err(|_| Code::Malformed)?;
    if control.len() > 2048 {
        return Err(Code::Limit.into());
    }
    for line in control.lines() {
        let (start, length) = line.split_once(' ').ok_or(Code::Malformed)?;
        let span = range(start, length)?;
        let [_, _, _, (_, Text(first)), (_, Text(n))] = span.fields() else {
            return Err(Code::Malformed.into());
        };
        println!(
            "{} {} {} {} {}",
            span.id().as_str(),
            span.generation().get(),
            first,
            n,
            span.end().get()
        );
    }
    Ok(())
}
