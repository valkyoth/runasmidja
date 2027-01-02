use runasmidja_api_model::{Code, Field, Scalar};

/// Argument type including its complete set of accepted values. This
/// public profile refuses all secret references, even if a field is optional.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Rule {
    /// Exactly one short reviewed token, with the given default when omitted.
    Choice {
        /// Accepted tokens.
        values: &'static [&'static str],
        /// Used only when absent.
        default: &'static str,
    },
    /// A required unsigned byte. Its text spelling is never accepted.
    Byte {
        /// Public synthetic fixture, never a fallback for a missing field.
        example: u8,
    },
    /// A private reference. No public controls, inline values or defaults.
    SecretRef,
}

/// A named, typed field in the operation's arguments object.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Argument {
    /// Exact field key.
    pub name: &'static str,
    /// Human-readable label.
    pub label: &'static str,
    /// How to validate and render this field.
    pub rule: Rule,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Bound {
    None,
    Choice(&'static str),
    Byte(u8),
}

pub(crate) fn parse(argument: Option<Argument>, fields: &[Field<'_>]) -> Result<Bound, Code> {
    let value = match (argument, fields) {
        (None, []) => return Ok(Bound::None),
        (Some(_), []) => None,
        (Some(arg), [(name, value)]) if *name == arg.name => Some(*value),
        _ => return Err(Code::Malformed),
    };
    match (argument.ok_or(Code::Malformed)?.rule, value) {
        (Rule::Choice { default, .. }, None) => Ok(Bound::Choice(default)),
        (Rule::Choice { values, .. }, Some(Scalar::Text(token))) => values
            .iter()
            .copied()
            .find(|&v| v == token)
            .map(Bound::Choice)
            .ok_or(Code::Malformed),
        (Rule::Byte { .. }, Some(Scalar::Integer(n))) => {
            u8::try_from(n).map(Bound::Byte).map_err(|_| Code::Range)
        }
        (Rule::SecretRef, _) => Err(Code::Denied),
        _ => Err(Code::Malformed),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn integer_bound_and_secret_denial() {
        let field = |rule| {
            Some(Argument {
                name: "mask",
                label: "Mask",
                rule,
            })
        };
        for n in [0, 1, 254, 255, 256, u32::MAX] {
            let input = [("mask", Scalar::Integer(n))];
            assert_eq!(
                parse(field(Rule::Byte { example: 32 }), &input),
                u8::try_from(n).map(Bound::Byte).map_err(|_| Code::Range)
            );
            assert_eq!(parse(field(Rule::SecretRef), &input), Err(Code::Denied));
        }
        for args in [&[][..], &[("mask", Scalar::Text("12"))]] {
            assert_eq!(
                parse(field(Rule::Byte { example: 32 }), args),
                Err(Code::Malformed)
            );
            assert_eq!(parse(field(Rule::SecretRef), args), Err(Code::Denied));
        }
    }
}
