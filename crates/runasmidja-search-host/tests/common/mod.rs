//! In-memory contract harness. Synthetic handles and ranking only.
use runasmidja_application::search::{
    Authority, Bookmark, Candidate, Record, Sensitivity, Snapshot,
};
use runasmidja_ports::search::{
    Actor, Capabilities, Cursor, Error, Kind, Page, Request, SearchService,
};
use runasmidja_search_host::{begin, select};
use std::cell::{Cell, RefCell};
use std::num::NonZeroU64;
use std::pin::pin;
use std::task::{Context, Poll, Waker};

pub const MEMBER: Actor = Actor {
    principal: NonZeroU64::MIN,
    workspace: NonZeroU64::MAX,
};

pub const PROFILES: &[&str] = &[
    "repository",
    #[cfg(feature = "meilisearch-contract")]
    "meilisearch",
];

pub struct Fixture {
    pub name: &'static str,
    pub snapshot: Cell<Snapshot>,
    pub member: Cell<bool>,
    pub candidates: Vec<Candidate>,
    pub rows: Vec<Record<'static>>,
    pub previous: RefCell<Option<Bookmark>>,
    pub provider_calls: Cell<usize>,
    pub authority_reads: Cell<usize>,
    pub issued: Cell<u64>,
    pub fault: Option<Fault>,
}

#[derive(Clone, Copy, Eq, PartialEq)]
pub enum Fault {
    LostAuthority,
    ReadFailed,
    ChangedIndex,
    Revoked,
    Issuer,
    DuplicateHandle,
    Storage,
    Offline,
}

impl Fixture {
    pub fn new(name: &'static str, count: u64) -> Result<Self, Error> {
        let profile = select(name)?;
        let rows: Vec<_> = (1..=count)
            .map(|id| Record {
                actor: MEMBER,
                object: Candidate {
                    workspace: MEMBER.workspace,
                    id: NonZeroU64::new(id).unwrap_or(NonZeroU64::MAX),
                    revision: NonZeroU64::MIN,
                },
                readable: true,
                approved: true,
                sensitivity: Sensitivity::Nonsensitive,
                kind: if id % 2 == 0 {
                    Kind::Recipe
                } else {
                    Kind::Collection
                },
                title: "Test title",
            })
            .collect();
        let mut candidates: Vec<_> = rows.iter().map(|row| row.object).collect();
        if profile == Capabilities::EventualRanked {
            candidates.reverse();
        }
        Ok(Self {
            name,
            candidates,
            rows,
            snapshot: Cell::new(Snapshot {
                authority: NonZeroU64::MIN,
                index: NonZeroU64::MIN,
                profile,
            }),
            member: Cell::new(true),
            previous: RefCell::new(None),
            provider_calls: Cell::new(0),
            authority_reads: Cell::new(0),
            issued: Cell::new(0),
            fault: None,
        })
    }

    pub fn page(
        &self,
        actor: Actor,
        term: &str,
        limit: u64,
        cursor: Option<Cursor>,
    ) -> Result<Page, Error> {
        let request = Request::new(term, limit, cursor)?;
        let mut task = pin!(self.search(actor, request));
        let Poll::Ready(result) = task.as_mut().poll(&mut Context::from_waker(Waker::noop()))
        else {
            return Err(Error::Unavailable);
        };
        result
    }

    fn issue(&self) -> Result<Cursor, Error> {
        if self.fault == Some(Fault::Issuer) {
            return Err(Error::Unsupported);
        }
        if self.fault != Some(Fault::DuplicateHandle) {
            self.issued.set(self.issued.get() + 1);
        }
        // Deliberately predictable test-only values. No deployed issuer.
        Cursor::parse(&format!("{:032}", self.issued.get()))
    }
}

impl SearchService for Fixture {
    fn capabilities(&self) -> Capabilities {
        self.snapshot.get().profile
    }

    async fn search(&self, actor: Actor, request: Request) -> Result<Page, Error> {
        let (page, mark) = {
            let previous = self.previous.borrow();
            let saved = request.cursor().and(previous.as_ref());
            let checked = begin(self.name, self, actor, request, saved)?;
            self.provider_calls.set(self.provider_calls.get() + 1);
            if self.fault == Some(Fault::Offline) {
                return Err(Error::Unavailable);
            }
            checked.project(&self.candidates, || self.issue())?
        };
        if mark.is_some() && self.fault == Some(Fault::Storage) {
            return Err(Error::Unavailable);
        }
        self.previous.replace(mark);
        Ok(page)
    }
}

impl Authority for Fixture {
    fn snapshot(&self, _actor: Actor) -> Result<Snapshot, Error> {
        if !self.member.get() {
            return Err(Error::Unsupported);
        }
        Ok(self.snapshot.get())
    }

    fn current(&self, _actor: Actor, id: NonZeroU64) -> Result<Option<Record<'_>>, Error> {
        self.authority_reads.set(self.authority_reads.get() + 1);
        let mut snapshot = self.snapshot.get();
        if self.authority_reads.get() == 2 {
            match self.fault {
                Some(Fault::LostAuthority) => self.member.set(false),
                Some(Fault::ReadFailed) => return Err(Error::InvalidQuery),
                Some(Fault::ChangedIndex) => snapshot.index = NonZeroU64::MAX,
                Some(Fault::Revoked) => snapshot.authority = NonZeroU64::MAX,
                _ => {}
            }
            self.snapshot.set(snapshot);
        }
        let offset = usize::try_from(id.get() - 1).map_err(|_| Error::Unavailable)?;
        Ok(self.rows.get(offset).copied())
    }
}

pub fn ids(page: &Page) -> Vec<u64> {
    page.hits().map(|hit| hit.id.get()).collect()
}
