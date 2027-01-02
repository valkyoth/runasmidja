use crate::{Argument, Descriptor, Kernel, Rule};
use runasmidja_api_model::Code;
use runasmidja_core::{Capabilities, Shape, ValueKind::Bytes, seed};
use runasmidja_kernel::hex;

/// Ordered, public local catalogue. Use the ID and revision for persistence.
/// The position is only meaningful within this build.
pub static CATALOGUE: &[Descriptor] = &[
    Descriptor {
        kernel: Kernel::DecodeHex,
        id: hex::ID,
        revision: hex::REVISION,
        title: "Hex decoder",
        help: "Read a pair of hex digits for each byte. Both letter cases work. Omit spaces and prefixes.",
        aliases: &["Hexadecimal", "Base16", "Bytes"],
        input: Bytes,
        output: Bytes,
        input_limit: seed::INPUT,
        output_limit: seed::INPUT / 2,
        shape: hex::SHAPE,
        requires: hex::REQUIRES,
        lossy: true,
        argument: None,
        errors: &[Code::InvalidDigit, Code::MissingDigit, Code::Limit],
        sample: "4869",
        result: "Hi",
    },
    Descriptor {
        kernel: Kernel::EncodeHex,
        id: hex::ENCODE_ID,
        revision: hex::ENCODE_REVISION,
        title: "Hex encoder",
        help: "Write two hex digits per byte. Letter case changes the spelling of digits A to F.",
        aliases: &["Hexadecimal", "Base16", "Bytes"],
        input: Bytes,
        output: Bytes,
        input_limit: seed::INPUT,
        output_limit: seed::OUTPUT,
        shape: hex::SHAPE,
        requires: hex::REQUIRES,
        lossy: false,
        argument: Some(Argument {
            name: "case",
            label: "Letter case",
            rule: Rule::Choice {
                values: &["lower", "upper"],
                default: "lower",
            },
        }),
        errors: &[Code::Limit],
        sample: "Ok",
        result: "4f6b",
    },
];

fn text(s: &str, max: usize) -> bool {
    !s.is_empty()
        && s.len() <= max
        && s.trim() == s
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b" .,?!()-/".contains(&b))
}

fn token(s: &str) -> bool {
    (1..=16).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_lowercase())
}

fn unique<T: Eq>(values: &[T]) -> bool {
    values
        .iter()
        .enumerate()
        .all(|(i, v)| !values.iter().take(i).any(|p| p == v))
}

fn accepted(arg: Argument) -> bool {
    token(arg.name)
        && text(arg.label, 48)
        && match arg.rule {
            Rule::Choice { values, default } => {
                (2..=8).contains(&values.len())
                    && values.contains(&default)
                    && values.iter().all(|v| token(v))
                    && unique(values)
            }
            Rule::Byte => true,
            Rule::SecretRef => false,
        }
}

/// Validate a proposed public catalogue before generating any trusted assets.
/// Missing mandatory fields cannot be represented in Rust. This check also
/// rejects placeholders, duplicate dispatch, private fields and host authority.
pub fn verify(rows: &[Descriptor]) -> Result<(), Code> {
    if !(1..=16).contains(&rows.len()) {
        return Err(Code::Range);
    }
    for (i, row) in rows.iter().enumerate() {
        let recipe = row.recipe()?;
        if rows
            .iter()
            .take(i)
            .any(|earlier| earlier.id == row.id || earlier.kernel == row.kernel)
            || !text(row.title, 48)
            || !text(row.help, 180)
            || row.aliases.len() > 8
            || !row.aliases.iter().all(|s| text(s, 48))
            || !unique(row.aliases)
            || !(1..=8).contains(&row.errors.len())
            || !unique(row.errors)
            || !text(row.sample, 48)
            || !text(row.result, 96)
            || !(1..=seed::INPUT).contains(&row.input_limit)
            || !(1..=seed::OUTPUT).contains(&row.output_limit)
            || row.sample.len() > row.input_limit
            || row.result.len() > row.output_limit
            || row.argument.is_some_and(|arg| !accepted(arg))
        {
            return Err(Code::Malformed);
        }
        if row.requires != Capabilities::NONE {
            return Err(Code::Denied);
        }
        if row.shape != Shape::Streaming
            || (row.input, row.output) != (Bytes, Bytes)
            || !matches!(
                (row.kernel, row.argument.map(|a| a.rule)),
                (Kernel::DecodeHex, None) | (Kernel::EncodeHex, Some(Rule::Choice { .. }))
            )
        {
            return Err(Code::Malformed);
        }
        // Public metadata must correspond to an actual dispatch and every
        // offered choice must bind on that exact revision.
        let installed = crate::resolve(recipe)?;
        if installed != row {
            return Err(Code::Malformed);
        }
        if let Some(Argument {
            name,
            rule: Rule::Choice { values, .. },
            ..
        }) = row.argument
        {
            for value in values {
                crate::bind(recipe, &[(name, runasmidja_api_model::Scalar::Text(value))])?;
            }
        }
    }
    Ok(())
}
