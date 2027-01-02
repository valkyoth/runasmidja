//! The reviewed, allocation-free local operation catalogue. Descriptor text
//! is exclusively static. Parsing a reference never adds an operation.
#![no_std]
#![forbid(unsafe_code)]

mod argument;
mod catalogue;

pub use argument::{Argument, Rule};
pub use catalogue::{CATALOGUE, verify};

use runasmidja_api_model::{Code, Field, OperationId, Recipe, Revision};
use runasmidja_core::{Capabilities, Shape, ValueKind};
use runasmidja_kernel::hex::Case;

/// The installed kernel family. Never use a discriminant as a wire ID.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Kernel {
    /// Decode even-length strict hexadecimal bytes.
    DecodeHex,
    /// Encode bytes using ASCII pairs.
    EncodeHex,
}

/// Exact, validated semantics. This is data without any permission to run.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Instruction {
    /// Hexadecimal byte pairs to bytes.
    DecodeHex,
    /// Bytes to hexadecimal pairs with an explicit letter case.
    EncodeHex(Case),
}

/// Publicly reviewable, payload-free metadata. The descriptor has no
/// function pointer, network address, or dynamic registration mechanism.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Descriptor {
    /// Closed dispatch identity.
    pub kernel: Kernel,
    /// Stable wire identifier.
    pub id: &'static str,
    /// Exact semantics, independent of the envelope.
    pub revision: u32,
    /// Short display label.
    pub title: &'static str,
    /// Reviewed help text.
    pub help: &'static str,
    /// Additional literal local search terms.
    pub aliases: &'static [&'static str],
    /// Required input representation.
    pub input: ValueKind,
    /// Produced representation on success.
    pub output: ValueKind,
    /// Largest accepted complete input in bytes.
    pub input_limit: usize,
    /// Largest complete output in bytes.
    pub output_limit: usize,
    /// Execution shape, independent of host requirements.
    pub shape: Shape,
    /// Capabilities that must be authorized separately.
    pub requires: Capabilities,
    /// True if distinct accepted inputs can produce identical output.
    pub lossy: bool,
    /// Public argument definition, if any.
    pub argument: Option<Argument>,
    /// Stable operation error codes, independent of transport failures.
    pub errors: &'static [Code],
    /// Synthetic UTF-8 bytes for the default configuration.
    pub sample: &'static str,
    /// Exact result for the sample, expressed as UTF-8.
    pub result: &'static str,
}

impl Descriptor {
    /// The public identity. Availability still depends on the selected client.
    pub fn recipe(&self) -> Result<Recipe<'static>, Code> {
        Ok(Recipe {
            operation: OperationId::parse(self.id)?,
            revision: Revision::new(self.revision)?,
        })
    }
}

/// Resolve only an installed identity and its exact semantic revision.
pub fn resolve(recipe: Recipe<'_>) -> Result<&'static Descriptor, Code> {
    let descriptor = CATALOGUE
        .iter()
        .find(|row| row.id == recipe.operation.as_str())
        .ok_or(Code::Operation)?;
    if descriptor.revision != recipe.revision.get() {
        return Err(Code::Revision);
    }
    Ok(descriptor)
}

/// Canonicalize arguments without retaining borrowed strings. A wire
/// adapter must preserve duplicate fields and scalar types before binding.
pub fn bind(recipe: Recipe<'_>, fields: &[Field<'_>]) -> Result<Instruction, Code> {
    use argument::Bound;
    let descriptor = resolve(recipe)?;
    let value = argument::parse(descriptor.argument, fields)?;
    match (descriptor.kernel, value) {
        (Kernel::DecodeHex, Bound::None) => Ok(Instruction::DecodeHex),
        (Kernel::EncodeHex, Bound::Choice("lower")) => Ok(Instruction::EncodeHex(Case::Lower)),
        (Kernel::EncodeHex, Bound::Choice("upper")) => Ok(Instruction::EncodeHex(Case::Upper)),
        _ => Err(Code::Malformed),
    }
}
