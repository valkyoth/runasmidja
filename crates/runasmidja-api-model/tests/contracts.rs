//! Closed control envelopes, opaque identities and exact positions.
#![forbid(unsafe_code)]
use runasmidja_api_model::{
    ArtifactId, ArtifactRef, Code, Field, KeyId, OperationId, ParameterId, PolicyId, PurposeId,
    Recipe, Revision,
    Scalar::{Integer, Text},
    SuiteId,
};

fn span<'a>(start: &'a str, len: &'a str) -> [Field<'a>; 5] {
    [
        ("schema", Integer(1)),
        ("artifact", Text("a_1-X")),
        ("generation", Integer(1)),
        ("offset", Text(start)),
        ("length", Text(len)),
    ]
}

#[test]
fn exact_large_positions() -> Result<(), Code> {
    for n in [
        0,
        1,
        1u64 << 32,
        (1 << 53) - 1,
        1 << 53,
        (1 << 53) + 1,
        u64::MAX - 1,
        u64::MAX,
    ] {
        let token = n.to_string();
        let data = span(&token, "0");
        for rotation in 0..data.len() {
            let mut fields = data;
            fields.rotate_left(rotation);
            let value = ArtifactRef::from_fields(&fields)?;
            assert_eq!(value.start().get(), n);
            assert_eq!(value.length(), 0);
            assert_eq!(value.end().get(), n);
            assert_eq!(value.generation().get(), 1);
            assert_eq!(value.id().as_str(), "a_1-X");
            assert!(value.fields() == data);
            assert_eq!(ArtifactRef::from_fields(&value.fields())?, value);
            assert!(!format!("{value:?}").contains("a_1-X"));
        }
    }
    let largest = ArtifactRef::from_fields(&span("0", "18446744073709551615"))?;
    assert_eq!(largest.end().get(), u64::MAX);
    assert_eq!(
        ArtifactRef::from_fields(&span("1", "18446744073709551615")),
        Err(Code::Range)
    );
    assert_eq!(
        ArtifactRef::from_fields(&span("18446744073709551616", "0")),
        Err(Code::Range)
    );
    Ok(())
}

#[test]
fn malformed_decimals_and_typed_fields() {
    for s in [
        "",
        "00",
        "02",
        "-1",
        "+1",
        "1 ",
        " 1",
        "1e3",
        "2.0",
        "0x1",
        "１",
        "1\n",
        "9_9",
        "9\0",
        "100000000000000000000",
    ] {
        assert_eq!(
            ArtifactRef::from_fields(&span(s, "1")),
            Err(Code::Malformed)
        );
        assert_eq!(
            ArtifactRef::from_fields(&span("1", s)),
            Err(Code::Malformed)
        );
    }
    for i in 0..5 {
        for edit in 0..4 {
            let mut data = span("100", "15");
            match edit {
                0 => data[i].0 = "unknown",
                1 => data[i] = data[(i + 1) % 5],
                2 => {
                    data[i].1 = match data[i].1 {
                        Integer(_) => Text("1"),
                        Text(_) => Integer(1),
                    }
                }
                _ => {
                    data.rotate_left(i);
                    assert!(ArtifactRef::from_fields(&data[1..]).is_err());
                    continue;
                }
            }
            assert!(ArtifactRef::from_fields(&data).is_err());
        }
    }
    let mut extra = span("1", "0").to_vec();
    extra.push(("authority", Text("local")));
    assert_eq!(ArtifactRef::from_fields(&extra), Err(Code::Malformed));
}

#[test]
fn tokens_are_bounded_and_keep_versions_separate() -> Result<(), Code> {
    for name in [
        "", "hex", "a.", "xx..xx", ".xx", "Z.a", "a.A", "a.0b", "a.-n", "a.a-", "a.a--b", "a.\n",
        "a.\0", "a.é",
    ] {
        assert_eq!(OperationId::parse(name), Err(Code::Malformed));
    }
    let limit = format!("a.{}", "x".repeat(62));
    assert_eq!(OperationId::parse(&limit)?.as_str(), limit);
    assert!(OperationId::parse(&(limit + "x")).is_err());
    assert_eq!(OperationId::parse("test.v2-a")?.as_str(), "test.v2-a");
    for id in [
        "",
        ".",
        "../dir",
        "C:\\a",
        "abc ",
        "/",
        "test?id",
        "https://hidden",
        "a\n",
        "é",
    ] {
        assert!(ArtifactId::parse(id).is_err());
    }
    assert!(ArtifactId::parse(&"a".repeat(64)).is_ok());
    assert!(ArtifactId::parse(&"a".repeat(65)).is_err());
    let fields = [
        ("operation", Text("hex.decode")),
        ("schema", Integer(1)),
        ("revision", Integer(100)),
    ];
    let recipe = Recipe::from_fields(&fields)?;
    assert_eq!(recipe.revision.get(), 100);
    assert_eq!(Recipe::from_fields(&recipe.fields())?, recipe);
    for (field, why) in [
        (("schema", Integer(2)), Code::Schema),
        (("schema", Text("1")), Code::Malformed),
        (("revision", Integer(1)), Code::Malformed),
        (("required", Text("x")), Code::Malformed),
    ] {
        assert_eq!(
            Recipe::from_fields(&[fields[0], field, fields[2]]),
            Err(why)
        );
    }
    assert!(Recipe::from_fields(&[fields[0], fields[1], ("revision", Integer(0))]).is_err());
    assert_eq!(Revision::new(1)?, Revision::FIRST);
    Ok(())
}

#[test]
fn ascii_name_grammar_matches_independent_split_check() {
    fn valid(s: &str) -> bool {
        s.contains('.')
            && s.split('.').all(|segment| {
                segment.starts_with(|c: char| c.is_ascii_lowercase())
                    && !segment.contains("--")
                    && !segment.ends_with('-')
                    && segment
                        .chars()
                        .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-')
            })
    }
    let alphabet = ['b', '-', '.', '5', 'A', 'é', '/', ' '];
    for a in alphabet {
        for b in alphabet {
            for c in alphabet {
                for d in alphabet {
                    let token = format!("a.{a}{b}{c}{d}");
                    assert_eq!(OperationId::parse(&token).is_ok(), valid(&token));
                }
            }
        }
    }
}

#[test]
fn policy_identifiers_are_nonzero_versioned_and_redacted() -> Result<(), Code> {
    macro_rules! check {
        ($id:ty) => {
            assert!(<$id>::new(0, 1).is_err());
            assert!(<$id>::new(1, 0).is_err());
            let token = <$id>::new(47432, u32::MAX)?;
            assert_eq!(token.parts(), (47432, u32::MAX));
            assert_ne!(token, <$id>::new(47432, 1)?);
            assert!(!format!("{token:?}").contains("47432"));
        };
    }
    check!(KeyId);
    check!(ParameterId);
    check!(PolicyId);
    check!(SuiteId);
    check!(PurposeId);
    Ok(())
}
