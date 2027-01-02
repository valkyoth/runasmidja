use crate::{Argument, Descriptor, Kernel, Rule};
use runasmidja_api_model::Code;
use runasmidja_core::{
    Capabilities, Shape,
    ValueKind::{Bytes, Utf8},
    seed,
};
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
    Descriptor {
        kernel: Kernel::DecodeText,
        id: "text.decode",
        revision: 1,
        title: "UTF-8 decoder",
        help: "Read bytes as strict UTF-8. Invalid or incomplete sequences stop the recipe.",
        aliases: &["Text", "Unicode", "UTF8"],
        input: Bytes,
        output: Utf8,
        input_limit: seed::INPUT,
        output_limit: seed::INPUT,
        shape: Shape::WholeInput,
        requires: Capabilities::NONE,
        lossy: false,
        argument: None,
        errors: &[Code::InvalidUtf8, Code::Limit],
        sample: "Hello",
        result: "Hello",
    },
    Descriptor {
        kernel: Kernel::EncodeText,
        id: "text.encode",
        revision: 1,
        title: "UTF-8 encoder",
        help: "Return the exact bytes of a UTF-8 text value without changing the characters.",
        aliases: &["Text", "Unicode", "UTF8"],
        input: Utf8,
        output: Bytes,
        input_limit: seed::INPUT,
        output_limit: seed::INPUT,
        shape: Shape::Streaming,
        requires: Capabilities::NONE,
        lossy: false,
        argument: None,
        errors: &[Code::Limit],
        sample: "Hello",
        result: "Hello",
    },
    Descriptor {
        kernel: Kernel::Xor,
        id: "bytes.xor",
        revision: 1,
        title: "Byte XOR",
        help: "Toggle the selected bits of each byte with a public mask. This provides no secrecy.",
        aliases: &["Bitwise", "Mask"],
        input: Bytes,
        output: Bytes,
        input_limit: seed::INPUT,
        output_limit: seed::INPUT,
        shape: Shape::Streaming,
        requires: Capabilities::NONE,
        lossy: false,
        argument: Some(Argument {
            name: "mask",
            label: "Public mask",
            rule: Rule::Byte { example: 32 },
        }),
        errors: &[Code::Limit],
        sample: "Hi",
        result: "hI",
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
            Rule::Byte { .. } => true,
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
        match (
            row.kernel,
            row.shape,
            row.input,
            row.output,
            row.argument.map(|a| a.rule),
        ) {
            (Kernel::DecodeHex, Shape::Streaming, Bytes, Bytes, None)
            | (Kernel::EncodeHex, Shape::Streaming, Bytes, Bytes, Some(Rule::Choice { .. }))
            | (Kernel::DecodeText, Shape::WholeInput, Bytes, Utf8, None)
            | (Kernel::EncodeText, Shape::Streaming, Utf8, Bytes, None)
            | (Kernel::Xor, Shape::Streaming, Bytes, Bytes, Some(Rule::Byte { .. })) => {}
            _ => return Err(Code::Malformed),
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
