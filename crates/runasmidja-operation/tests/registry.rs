//! Verify public definitions and bindings against the actual byte kernels.
#![forbid(unsafe_code)]
use runasmidja_api_model::{
    Code, OperationId, Recipe, Revision,
    Scalar::{Integer, Text},
};
use runasmidja_core::{Budget, End, Shape, ValueKind};
use runasmidja_kernel::bytes::{Map, map_window, text};
use runasmidja_kernel::hex::{Case, Decoder, encode_window};
use runasmidja_operation::{CATALOGUE, Instruction, Rule, bind, resolve, verify};

fn recipe(id: &str) -> Result<Recipe<'_>, Code> {
    Ok(Recipe {
        operation: OperationId::parse(id)?,
        revision: Revision::FIRST,
    })
}

#[test]
fn every_registration_has_an_executable_example_and_exact_revision() -> Result<(), Code> {
    verify(CATALOGUE)?;
    for item in CATALOGUE {
        let recipe = item.recipe()?;
        assert_eq!(resolve(recipe)?, item);
        for rev in [2, u32::MAX] {
            let wrong = Recipe {
                revision: Revision::new(rev)?,
                ..recipe
            };
            assert_eq!(bind(wrong, &[]), Err(Code::Revision));
        }
        let budget = Budget::seed();
        let mut dest = [0x73; 96];
        let source = item.sample.as_bytes();
        let argument = item.argument.and_then(|arg| match arg.rule {
            Rule::Byte { example } => Some((arg.name, Integer(u32::from(example)))),
            _ => None,
        });
        let result = match bind(recipe, argument.as_slice())? {
            Instruction::Xor(mask) => {
                map_window(source, &mut dest, Map::Xor(mask), &budget).map_err(|_| Code::Failed)?
            }
            Instruction::DecodeText | Instruction::EncodeText => {
                text(source, &budget).map_err(|_| Code::Failed)?;
                map_window(source, &mut dest, Map::Copy, &budget).map_err(|_| Code::Failed)?
            }
            Instruction::DecodeHex => Decoder::new(&budget)
                .step(source, &mut dest, End::Eof)
                .map_err(|_| Code::Failed)?,
            Instruction::EncodeHex(case) => {
                encode_window(source, &mut dest, case, &budget).map_err(|_| Code::Failed)?
            }
        };
        assert_eq!(result.consumed, source.len());
        assert_eq!(&dest[..result.produced], item.result.as_bytes());
        assert!(dest[result.produced..].iter().all(|&b| b == 0x73));
    }
    assert_eq!(bind(recipe("user.alias")?, &[]), Err(Code::Operation));
    Ok(())
}

#[test]
fn choice_defaults_and_values_are_typed_and_exact() -> Result<(), Code> {
    let encode = recipe("hex.encode")?;
    let decode = recipe("hex.decode")?;
    let default = Instruction::EncodeHex(Case::Lower);
    assert_eq!(bind(encode, &[])?, default);
    assert_eq!(bind(encode, &[("case", Text("lower"))])?, default);
    assert_eq!(
        bind(encode, &[("case", Text("upper"))])?,
        Instruction::EncodeHex(Case::Upper)
    );
    for field in [
        ("CASE", Text("lower")),
        ("label", Text("upper")),
        ("case", Integer(1)),
        ("case", Text("")),
        ("case", Text("upper ")),
        ("case", Text("Upper")),
        ("case", Text("upper\0")),
        ("case", Text("ü")),
    ] {
        assert_eq!(bind(encode, &[field]), Err(Code::Malformed));
        assert_eq!(bind(decode, &[field]), Err(Code::Malformed));
    }
    let field = ("case", Text("upper"));
    assert_eq!(bind(decode, &[field]), Err(Code::Malformed));
    assert_eq!(bind(encode, &[field, field]), Err(Code::Malformed));
    assert_eq!(
        bind(encode, &[field, ("case", Text("lower"))]),
        Err(Code::Malformed)
    );
    Ok(())
}

#[test]
fn reject_incomplete_or_untrusted_metadata() {
    assert!(verify(&[]).is_err());
    let base = CATALOGUE[1];
    assert!(verify(&[base; 17]).is_err());
    assert!(verify(&[base, base]).is_err());
    for corrupt in [
        |d: &mut runasmidja_operation::Descriptor| d.title = "",
        |d| d.help = "<script>",
        |d| d.result = "\n",
        |d| d.aliases = &["alias", "alias"],
        |d| d.id = "bad",
        |d| d.revision = 0,
        |d| d.input_limit = 0,
        |d| d.output_limit = 65537,
        |d| d.shape = Shape::Seekable,
        |d| d.input = ValueKind::Utf8,
        |d| d.errors = &[],
        |d| d.errors = &[Code::Failed, Code::Failed],
        |d| d.argument = None,
        |d| d.requires.network = true,
        |d| d.requires.entropy = true,
        |d| d.requires.secrets = true,
        |d| d.requires.persistence = true,
    ] as [fn(&mut runasmidja_operation::Descriptor); 17]
    {
        let mut row = base;
        corrupt(&mut row);
        assert!(verify(&[row]).is_err());
    }
    for rule in [
        Rule::SecretRef,
        Rule::Choice {
            values: &["red", "blue"],
            default: "red",
        },
        Rule::Byte { example: 32 },
        Rule::Choice {
            values: &["a", "a"],
            default: "a",
        },
        Rule::Choice {
            values: &["upper", "lower"],
            default: "missing",
        },
        Rule::Choice {
            values: &["upper", "<script>"],
            default: "upper",
        },
    ] {
        let mut row = base;
        if let Some(ref mut field) = row.argument {
            field.rule = rule;
        }
        assert!(verify(&[row]).is_err());
    }
}
