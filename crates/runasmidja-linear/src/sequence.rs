use crate::{Draft, MAX_STEPS};
use runasmidja_api_model::{Code, Scalar};
use runasmidja_operation::{CATALOGUE, Rule, bind};

/// Fixed-capacity adapter for local hosts. The slots are build-local,
/// never a durable format or an authorization decision. Only canonical
/// catalogue strings and bounded public numbers survive admission.
#[derive(Default)]
pub struct Sequence {
    slots: Option<[Draft<'static>; MAX_STEPS]>,
    length: usize,
}

impl Sequence {
    /// Empty draft.
    pub const fn new() -> Self {
        Self {
            slots: None,
            length: 0,
        }
    }

    /// Check the exact next position and declared revision. In the compact
    /// host representation, 0 omits an argument. Choices are one-based
    /// catalogue indices. A byte is its public numeric value plus one.
    pub fn push(
        &mut self,
        index: usize,
        slot: usize,
        revision: u32,
        argument: u32,
    ) -> Result<(), Code> {
        if self.length != index || index >= MAX_STEPS {
            return Err(Code::Range);
        }
        let row = CATALOGUE.get(slot).ok_or(Code::Operation)?;
        let recipe = row.recipe()?;
        if recipe.revision.get() != revision {
            return Err(Code::Revision);
        }
        let argument = if let Some(value) = argument.checked_sub(1) {
            let field = row.argument.ok_or(Code::Malformed)?;
            let scalar = match field.rule {
                Rule::Choice { values, .. } => {
                    let n = usize::try_from(value).map_err(|_| Code::Range)?;
                    Scalar::Text(values.get(n).ok_or(Code::Range)?)
                }
                Rule::Byte { .. } => Scalar::Integer(value),
                Rule::SecretRef => return Err(Code::Denied),
            };
            Some((field.name, scalar))
        } else {
            None
        };
        bind(recipe, argument.as_slice())?;
        let draft = Draft { recipe, argument };
        let slots = self.slots.get_or_insert([draft; MAX_STEPS]);
        *slots.get_mut(index).ok_or(Code::Range)? = draft;
        self.length += 1;
        Ok(())
    }

    /// Only accepted fields. A host must abandon the command on any error.
    pub fn draft(&self) -> &[Draft<'static>] {
        self.slots
            .as_ref()
            .and_then(|s| s.get(..self.length))
            .unwrap_or_default()
    }
}
