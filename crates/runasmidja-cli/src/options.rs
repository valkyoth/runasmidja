//! CLI flags carry public operation metadata only. Read all payload from stdin.
use super::Command;
use runasmidja::operation::{CATALOGUE, Rule};
use runasmidja_linear::Sequence;

pub(crate) fn parse() -> Option<(Command, Sequence)> {
    let mut args = std::env::args_os().skip(1);
    let mut steps = Sequence::new();
    let command = match args.next() {
        None => Command::Decode,
        Some(flag) if flag == "--find" && args.next().is_none() => Command::Find,
        Some(flag) if flag == "--recipe" => {
            for (index, token) in args.enumerate() {
                let (slot, revision, argument) = step(token.to_str()?)?;
                steps.push(index, slot, revision, argument).ok()?;
            }
            if steps.draft().is_empty() {
                return None;
            }
            Command::Recipe
        }
        _ => return None,
    };
    Some((command, steps))
}

fn decimal(s: &str) -> Option<u32> {
    if s.len() > 10 || (s.len() > 1 && s.starts_with('0')) || !s.bytes().all(|b| b.is_ascii_digit())
    {
        return None;
    }
    s.parse().ok()
}

fn step(token: &str) -> Option<(usize, u32, u32)> {
    if token.len() > 96 {
        return None;
    }
    let (id, rest) = token.split_once('@')?;
    let (slot, row) = CATALOGUE.iter().enumerate().find(|(_, d)| d.id == id)?;
    let (revision, argument) = if let Some((rev, s)) = rest.split_once('=') {
        let value = match row.argument?.rule {
            Rule::Choice { values, .. } => {
                u32::try_from(values.iter().position(|&v| v == s)?).ok()?
            }
            Rule::Byte { .. } => decimal(s)?,
            Rule::SecretRef => return None,
        };
        (rev, value.checked_add(1)?)
    } else {
        (rest, 0)
    };
    Some((slot, decimal(revision)?, argument))
}
