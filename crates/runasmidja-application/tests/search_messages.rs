//! Typed, duplicate-preserving message checks. No transport parser.
#![forbid(unsafe_code)]
use runasmidja_api_model::Scalar::{Integer, Text};
use runasmidja_application::search::saved_request;
use runasmidja_ports::search::{Cursor, Error};

const HANDLE: &str = "0123456789abcdefghijABCDEFGHIJ-_";

#[test]
fn first_and_later_pages_have_no_user_selected_authority() -> Result<(), Error> {
    let mut fields = [
        ("schema", Integer(1)),
        ("query", Text("test")),
        ("limit", Integer(1)),
        ("cursor", Text(HANDLE)),
    ];
    let first = saved_request(&fields[..3])?;
    assert_eq!(first.query().as_str(), "test");
    assert_eq!(first.limit(), 1);
    assert!(first.cursor().is_none());
    for _ in 0..4 {
        fields.rotate_left(1);
        let later = saved_request(&fields)?;
        assert!(later.cursor() == Some(Cursor::parse(HANDLE)?));
        for n in 0..3 {
            assert_eq!(saved_request(&fields[..n]).err(), Some(Error::Malformed));
        }
    }
    for key in [
        "actor",
        "workspace",
        "principal",
        "filter",
        "sort",
        "backend",
        "key",
        "scope",
        "highlight",
        "facet",
        "offset",
        "provider",
        "authorization",
        "Query",
        "query ",
    ] {
        fields[3] = (key, Text("extra"));
        assert_eq!(saved_request(&fields).err(), Some(Error::Malformed));
    }
    for index in 0..3 {
        fields[3] = fields[index];
        assert_eq!(saved_request(&fields).err(), Some(Error::Malformed));
    }
    Ok(())
}

#[test]
fn reject_ambiguous_continuations_limits_and_versions() {
    let message = [
        ("schema", Integer(1)),
        ("query", Text("term")),
        ("limit", Integer(1)),
        ("cursor", Text(HANDLE)),
    ];
    let mut too_many = message.to_vec();
    too_many.push(message[3]);
    assert_eq!(saved_request(&too_many).err(), Some(Error::Malformed));
    for (n, field, reason) in [
        (0, ("schema", Integer(2)), Error::Schema),
        (0, ("schema", Text("1")), Error::Malformed),
        (1, ("query", Text(" ")), Error::InvalidQuery),
        (1, ("query", Integer(1)), Error::Malformed),
        (2, ("limit", Text("1")), Error::Malformed),
        (2, ("limit", Integer(u32::MAX)), Error::InvalidLimit),
        (2, ("limit", Integer(0)), Error::InvalidLimit),
        (3, ("cursor", Integer(10)), Error::Malformed),
        (3, ("cursor", Text("1")), Error::Restart),
        (3, ("cursor", Text("")), Error::Restart),
        (2, message[3], Error::Malformed),
    ] {
        let mut bad = message;
        bad[n] = field;
        assert_eq!(saved_request(&bad).err(), Some(reason));
    }
    for (error, token) in [
        (Error::Malformed, "malformed"),
        (Error::Schema, "unsupported_schema"),
        (Error::InvalidQuery, "invalid_query"),
        (Error::InvalidLimit, "invalid_limit"),
        (Error::Restart, "restart_search"),
        (Error::Unsupported, "unsupported_search"),
        (Error::Unavailable, "search_unavailable"),
    ] {
        assert_eq!(error.token(), token);
    }
}
