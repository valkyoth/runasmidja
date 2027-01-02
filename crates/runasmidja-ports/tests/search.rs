//! Public search vocabulary, closed buffers and byte limits.
#![forbid(unsafe_code)]

use runasmidja_ports::search::{
    Cursor, Error, Hit, Kind, PAGE_SIZE, Page, Query, Request, TEXT_BYTES, Title,
};
use std::num::NonZeroU64;

#[test]
fn utf8_bytes_not_scalars_and_no_silent_rewriting() -> Result<(), Error> {
    for s in ["a", "ñ", "𐍈", "one Two", " 北 "] {
        let q = Query::parse(s)?;
        assert_eq!(q.as_str(), s);
        assert!(q.matches(s));
        assert_eq!(Title::parse(s).ok_or(Error::Unavailable)?.as_str(), s);
    }
    for s in ["a".repeat(128), "Ж".repeat(64), "🔎".repeat(32)] {
        assert_eq!(s.len(), TEXT_BYTES);
        let q = Query::parse(&s)?;
        assert!(q.matches(&s));
        let long = s + "a";
        assert!(!q.matches(&long));
        assert_eq!(Query::parse(&long).err(), Some(Error::InvalidQuery));
        assert!(Title::parse(&long).is_none());
    }
    for term in [
        "",
        " ",
        "\u{a0}\u{3000}",
        "foo\r\n",
        "a\u{ad}",
        "x\u{61c}",
        "\0",
        "\u{feff}title",
        "x\u{2060}x",
        "x\u{200d}",
        "a\u{2028}",
        "a\u{202e}",
    ] {
        assert_eq!(Request::new(term, 2, None).err(), Some(Error::InvalidQuery));
        assert!(Title::parse(term).is_none());
    }
    for c in (0u8..=31).chain(127..=159) {
        let term = format!("safe{}name", char::from(c));
        assert!(Query::parse(&term).is_err());
        assert!(Title::parse(&term).is_none());
    }
    Ok(())
}

#[test]
fn invisible_fillers_and_tags_are_rejected_in_titles_and_queries() -> Result<(), Error> {
    for ch in ['\u{115f}', '\u{1160}', '\u{180e}', '\u{3164}', '\u{ffa0}']
        .into_iter()
        .chain('\u{fff9}'..='\u{fffb}')
        .chain('\u{e0000}'..='\u{e007f}')
    {
        for value in [ch.to_string(), format!("ok{ch}name")] {
            assert!(Title::parse(&value).is_none());
            assert_eq!(Query::parse(&value).err(), Some(Error::InvalidQuery));
        }
    }
    for value in ["한글", "🔎", "a\u{301}", "a\u{3163}", "a\u{3165}"] {
        assert_eq!(Query::parse(value)?.as_str(), value);
        assert!(Title::parse(value).is_some());
    }
    Ok(())
}

#[test]
fn braille_spacing_is_preserved_but_cannot_be_the_entire_label() -> Result<(), Error> {
    for value in ["\u{2800}", " \u{2800}\u{3000}\u{2800}", "\u{2800}\u{2800}"] {
        assert!(Title::parse(value).is_none());
        assert_eq!(Query::parse(value).err(), Some(Error::InvalidQuery));
    }
    let text = "\u{2801}\u{2800}\u{2802}";
    assert_eq!(Query::parse(text)?.as_str(), text);
    assert_eq!(Title::parse(text).ok_or(Error::Unavailable)?.as_str(), text);
    Ok(())
}

#[test]
fn exact_literal_matching_is_shared() -> Result<(), Error> {
    assert!(Query::parse("TAG")?.matches("One tag"));
    assert!(!Query::parse(" tAg ")?.matches("oneTag"));
    assert!(Query::parse("å")?.matches("Småland"));
    assert!(!Query::parse("Å")?.matches("Småland"));
    assert!(!Query::parse("å")?.matches("a\u{30a}"));
    for term in [
        "*",
        "%",
        "_",
        "a.b",
        "[]",
        " OR ",
        "' OR 1=1",
        "<b>",
        "workspace=2",
    ] {
        assert!(Query::parse(term)?.matches(&format!("test{term}")));
        assert!(!Query::parse(term)?.matches("abc"));
    }
    Ok(())
}

#[test]
fn limit_refuses_before_narrowing() -> Result<(), Error> {
    for n in 0..=512u64 {
        let request = Request::new("x", n, None);
        if (1..=20).contains(&n) {
            assert_eq!(u64::from(request?.limit()), n);
        } else {
            assert_eq!(request.err(), Some(Error::InvalidLimit));
        }
    }
    for n in [u64::MAX, 1 << 32, (1 << 32) + 2] {
        assert_eq!(Request::new("x", n, None).err(), Some(Error::InvalidLimit));
    }
    Ok(())
}

#[test]
fn cursor_syntax_is_exact_and_round_trips() -> Result<(), Error> {
    for b in 0..=127u8 {
        let text = char::from(b).to_string().repeat(32);
        let result = Cursor::parse(&text);
        if b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-') {
            assert_eq!(result?.as_bytes(), text.as_bytes());
        } else {
            assert_eq!(result.err(), Some(Error::Restart));
        }
    }
    for bad in ["".into(), "x".repeat(31), "x".repeat(33), "é".repeat(16)] {
        assert_eq!(Cursor::parse(&bad).err(), Some(Error::Restart));
    }
    Ok(())
}

fn hit(n: u64) -> Result<Hit, Error> {
    Ok(Hit {
        id: NonZeroU64::new(n).ok_or(Error::Unavailable)?,
        kind: Kind::Collection,
        revision: NonZeroU64::MAX,
        title: Title::parse("Current").ok_or(Error::Unavailable)?,
    })
}

#[test]
fn pages_never_exceed_requested_capacity_or_duplicate_an_id() -> Result<(), Error> {
    assert_eq!(PAGE_SIZE, 20);
    assert!(size_of::<Page>() <= 4096);
    let cursor = Cursor::parse(&"A".repeat(32))?;
    for limit in 1..=20 {
        let request = Request::new("current", limit, None)?;
        let mut page = Page::new(&request);
        for n in 1..=limit {
            assert_eq!(page.continue_with(cursor), Err(Error::Unavailable));
            page.push(hit(n)?)?;
            assert_eq!(page.push(hit(n)?), Err(Error::Unavailable));
        }
        assert_eq!(page.push(hit(21)?), Err(Error::Unavailable));
        assert_eq!(page.hits().count() as u64, limit);
        page.continue_with(cursor)?;
        assert_eq!(page.continue_with(cursor), Err(Error::Unavailable));
        assert!(page.next() == Some(cursor));
    }
    Ok(())
}
