//! Same behavioral and negative vectors for both backend profiles.
#![forbid(unsafe_code)]
mod common;

use common::{Fault, Fixture, MEMBER, PROFILES, ids};
use runasmidja_application::search::{Bookmark, Candidate, Sensitivity};
use runasmidja_ports::search::{
    Actor, CANDIDATE_LIMIT, Capabilities, Cursor, Error, Kind, SearchService,
};
use runasmidja_search_host::select;
use std::num::NonZeroU64;

#[test]
fn operator_must_select_an_available_profile() -> Result<(), Error> {
    for name in [
        "",
        "Repository",
        "postgres",
        "auto",
        "meilisearch ",
        "repository\0",
    ] {
        assert_eq!(select(name), Err(Error::Unsupported));
    }
    assert_eq!(select("repository")?, Capabilities::CurrentById);
    #[cfg(feature = "meilisearch-contract")]
    assert_eq!(select("meilisearch")?, Capabilities::EventualRanked);
    #[cfg(not(feature = "meilisearch-contract"))]
    assert_eq!(select("meilisearch"), Err(Error::Unsupported));

    let fake = Fixture::new("repository", 3)?;
    let mut snapshot = fake.snapshot.get();
    snapshot.profile = Capabilities::EventualRanked;
    fake.snapshot.set(snapshot);
    assert_eq!(
        fake.page(MEMBER, "test", 2, None).err(),
        Some(Error::Unavailable)
    );
    assert_eq!(fake.provider_calls.get(), 0);
    Ok(())
}

#[test]
fn malformed_inputs_and_denied_membership_precede_provider_access() -> Result<(), Error> {
    for name in PROFILES {
        let fake = Fixture::new(name, 3)?;
        let profile = fake.capabilities();
        assert_eq!(profile.syntax(), "literal");
        assert!(!profile.typo_tolerance());
        for term in [
            "",
            " \t",
            "test\0",
            "\u{202e}",
            &"a".repeat(129),
            &"ø".repeat(65),
        ] {
            assert_eq!(
                fake.page(MEMBER, term, 1, None).err(),
                Some(Error::InvalidQuery)
            );
        }
        for limit in [0, 21, 257, u64::MAX] {
            assert_eq!(
                fake.page(MEMBER, "test", limit, None).err(),
                Some(Error::InvalidLimit)
            );
        }
        fake.member.set(false);
        assert_eq!(
            fake.page(MEMBER, "test", 2, None).err(),
            Some(Error::Unavailable)
        );
        assert_eq!(fake.provider_calls.get(), 0);
        assert_eq!(fake.authority_reads.get(), 0);
    }
    Ok(())
}

#[test]
fn only_approved_current_readable_matching_names_appear() -> Result<(), Error> {
    for name in PROFILES {
        let mut fake = Fixture::new(name, 15)?;
        fake.rows[0].title = "TEST <title>";
        fake.rows[1].actor.principal = NonZeroU64::MAX;
        fake.rows[2].actor.workspace = NonZeroU64::MIN;
        fake.rows[3].object.workspace = NonZeroU64::MIN;
        fake.rows[4].object.revision = NonZeroU64::MAX;
        fake.rows[5].object.id = NonZeroU64::MAX;
        fake.rows[6].readable = false;
        fake.rows[7].approved = false;
        fake.rows[8].sensitivity = Sensitivity::Sensitive;
        fake.rows[9].sensitivity = Sensitivity::Unknown;
        fake.rows[10].title = "Different title";
        fake.rows[11].title = "Test\0hidden";
        fake.rows[12].title = concat!(
            "Test",
            "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
            "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
        );
        fake.rows[13].title = "Latest test";
        fake.rows.pop(); // tombstone
        let valid = fake.rows[0].object;
        fake.candidates.extend([
            valid,
            Candidate {
                workspace: NonZeroU64::MIN,
                ..valid
            },
        ]);
        let page = fake.page(MEMBER, "tEst", 2, None)?;
        let mut hits: Vec<_> = page.hits().collect();
        assert_eq!(hits.len(), 2);
        hits.sort_by_key(|h| h.id);
        assert_eq!(
            (hits[0].id.get(), hits[0].kind, hits[0].title.as_str()),
            (1, Kind::Collection, "TEST <title>")
        );
        assert_eq!(
            (hits[1].id.get(), hits[1].kind, hits[1].title.as_str()),
            (14, Kind::Recipe, "Latest test")
        );
        assert!(hits.iter().all(|hit| hit.revision.get() == 1));
        assert!(page.next().is_none());
        assert_eq!(fake.issued.get(), 0);
        assert_eq!(fake.authority_reads.get(), 16);
        for term in ["%", "*", "workspace=2", "' OR 1=1"] {
            let empty = fake.page(MEMBER, term, 1, None)?;
            assert_eq!(empty.hits().count(), 0);
            assert!(empty.next().is_none());
        }
    }
    Ok(())
}

#[test]
fn denied_extras_cannot_create_a_continuation() -> Result<(), Error> {
    for name in PROFILES {
        let mut fake = Fixture::new(name, 5)?;
        for row in &mut fake.rows[1..] {
            row.readable = false;
        }
        let single = fake.page(MEMBER, "test", 1, None)?;
        assert_eq!(ids(&single), [1]);
        assert!(single.next().is_none());
        fake.rows[0].readable = false;
        let none = fake.page(MEMBER, "test", 1, None)?;
        assert_eq!(none.hits().count(), 0);
        assert!(none.next().is_none());
        assert_eq!(fake.issued.get(), 0);
    }
    Ok(())
}

#[test]
fn failures_at_any_stage_never_publish_partial_results_or_fallback() -> Result<(), Error> {
    for name in PROFILES {
        for fault in [
            Fault::Offline,
            Fault::LostAuthority,
            Fault::ReadFailed,
            Fault::ChangedIndex,
            Fault::Revoked,
            Fault::Issuer,
            Fault::Storage,
        ] {
            let mut fake = Fixture::new(name, 4)?;
            fake.fault = Some(fault);
            assert_eq!(
                fake.page(MEMBER, "test", 1, None).err(),
                Some(Error::Unavailable)
            );
            assert_eq!(fake.provider_calls.get(), 1);
            assert!(fake.previous.borrow().is_none());
        }
        let fake = Fixture::new(name, 65)?;
        assert_eq!(
            fake.page(MEMBER, "test", 1, None).err(),
            Some(Error::Unavailable)
        );
        assert_eq!(fake.authority_reads.get(), 0);
        assert_eq!(fake.issued.get(), 0);
    }
    Ok(())
}

#[test]
fn every_page_size_and_filter_pattern_preserves_the_visible_order() -> Result<(), Error> {
    assert_eq!(CANDIDATE_LIMIT, 64);
    assert!(size_of::<Bookmark>() <= 1536);
    for name in PROFILES {
        for limit in 1..=20u64 {
            for mask in [0, 1, 0x55, 0xaa, 0xe7, 0xff] {
                let mut fake = Fixture::new(name, 64)?;
                for (i, row) in fake.rows.iter_mut().enumerate() {
                    row.readable = mask & (1 << (i % 8)) != 0;
                }
                let mut expected: Vec<_> = (1..=64u64)
                    .filter(|id| mask & (1 << ((id - 1) % 8)) != 0)
                    .collect();
                if *name == "meilisearch" {
                    expected.reverse();
                }
                let mut seen = Vec::new();
                let mut cursor = None;
                for _ in 0..64 {
                    let page = fake.page(MEMBER, "test", limit, cursor)?;
                    assert!(page.hits().count() as u64 <= limit);
                    seen.extend(ids(&page));
                    assert_eq!(page.next().is_some(), seen.len() < expected.len());
                    cursor = page.next();
                    if cursor.is_none() {
                        break;
                    }
                    assert_eq!(page.hits().count() as u64, limit);
                }
                assert!(cursor.is_none());
                assert_eq!(seen, expected);
                assert!(fake.previous.borrow().is_none());
            }
        }
    }
    Ok(())
}

#[test]
fn exact_cursor_binding_and_current_authority_before_resuming() -> Result<(), Error> {
    for name in PROFILES {
        let fake = Fixture::new(name, 4)?;
        let first = fake.page(MEMBER, "test", 1, None)?;
        let cursor = first.next().ok_or(Error::Restart)?;
        let forged = Cursor::parse(&"_".repeat(32))?;
        for (actor, term, limit, handle) in [
            (
                Actor {
                    principal: NonZeroU64::MAX,
                    ..MEMBER
                },
                "test",
                1,
                cursor,
            ),
            (
                Actor {
                    workspace: NonZeroU64::MIN,
                    ..MEMBER
                },
                "test",
                1,
                cursor,
            ),
            (MEMBER, "TEST", 1, cursor),
            (MEMBER, "test ", 1, cursor),
            (MEMBER, "test", 2, cursor),
            (MEMBER, "test", 1, forged),
        ] {
            assert_eq!(
                fake.page(actor, term, limit, Some(handle)).err(),
                Some(Error::Restart)
            );
        }
        let original = fake.snapshot.get();
        for field in 0..3 {
            let mut changed = original;
            match field {
                0 => changed.authority = NonZeroU64::MAX,
                1 => changed.index = NonZeroU64::MAX,
                _ => {
                    changed.profile = match original.profile {
                        Capabilities::CurrentById => Capabilities::EventualRanked,
                        Capabilities::EventualRanked => Capabilities::CurrentById,
                    }
                }
            }
            fake.snapshot.set(changed);
            assert_eq!(
                fake.page(MEMBER, "test", 1, Some(cursor)).err(),
                Some(Error::Restart)
            );
        }
        fake.snapshot.set(original);
        fake.member.set(false);
        assert_eq!(
            fake.page(MEMBER, "test", 1, Some(cursor)).err(),
            Some(Error::Unavailable)
        );
        fake.member.set(true);
        assert_eq!(fake.provider_calls.get(), 1);
        let second = fake.page(MEMBER, "test", 1, Some(cursor))?;
        assert_ne!(ids(&first), ids(&second));
        assert!(second.next().is_some() && second.next() != first.next());
        assert_eq!(
            fake.page(MEMBER, "test", 1, Some(cursor)).err(),
            Some(Error::Restart)
        );
        fake.previous.replace(None);
        assert_eq!(
            fake.page(MEMBER, "test", 1, second.next()).err(),
            Some(Error::Restart)
        );
        assert_eq!(fake.provider_calls.get(), 2);
    }
    Ok(())
}

#[test]
fn rechecks_visible_set_even_when_provider_did_not_advance_watermark() -> Result<(), Error> {
    for name in PROFILES {
        let mut fake = Fixture::new(name, 3)?;
        let cursor = fake.page(MEMBER, "test", 1, None)?.next();
        fake.rows[1].readable = false;
        assert_eq!(
            fake.page(MEMBER, "test", 1, cursor).err(),
            Some(Error::Restart)
        );
        fake.rows[1].readable = true;
        fake.candidates.swap(0, 1);
        let order_error = if *name == "repository" {
            Error::Unavailable
        } else {
            Error::Restart
        };
        assert_eq!(
            fake.page(MEMBER, "test", 1, cursor).err(),
            Some(order_error)
        );
        fake.candidates.swap(0, 1);
        fake.fault = Some(Fault::DuplicateHandle);
        assert_eq!(
            fake.page(MEMBER, "test", 1, cursor).err(),
            Some(Error::Unavailable)
        );
    }
    Ok(())
}
