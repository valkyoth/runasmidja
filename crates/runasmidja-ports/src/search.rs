//! Saved metadata only. The caller supplies authority outside the client request.
//! No provider syntax, result totals, executable recipes or credentials.
use core::{future::Future, num::NonZeroU64};

mod text;
pub use text::{Cursor, Query, TEXT_BYTES, Title};

/// Maximum visible records per response.
pub const PAGE_SIZE: usize = 20;
/// Maximum complete candidate window for this contract.
pub const CANDIDATE_LIMIT: usize = 64;

/// Closed errors. Never attach a query, cursor or provider diagnostic.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error {
    /// Unexpected, duplicate, mistyped or missing fields.
    Malformed,
    /// Unsupported envelope version.
    Schema,
    /// Invalid or oversized search text.
    InvalidQuery,
    /// Invalid page size.
    InvalidLimit,
    /// Invalid, expired or incompatible continuation.
    Restart,
    /// Unsupported or disabled search configuration.
    Unsupported,
    /// No current authority, an inconsistent snapshot or a provider failure.
    Unavailable,
}

impl Error {
    /// Stable, payload-free category for clients. Expired and forged handles
    /// share a single response.
    pub const fn token(self) -> &'static str {
        match self {
            Self::Malformed => "malformed",
            Self::Schema => "unsupported_schema",
            Self::InvalidQuery => "invalid_query",
            Self::InvalidLimit => "invalid_limit",
            Self::Restart => "restart_search",
            Self::Unsupported => "unsupported_search",
            Self::Unavailable => "search_unavailable",
        }
    }
}

/// Independently authenticated, server-selected scope. Never parse from the query.
#[derive(Clone, Copy, Eq, PartialEq)]
pub struct Actor {
    /// Principal selected by the authenticated session.
    pub principal: NonZeroU64,
    /// Workspace whose current membership and permissions must be checked.
    pub workspace: NonZeroU64,
}

/// Common v1 command. Deliberately excludes actor, workspace and filter overrides.
#[derive(Clone, Copy)]
pub struct Request {
    query: Query,
    limit: u8,
    cursor: Option<Cursor>,
}

impl Request {
    /// Check sizes before narrowing integer fields or consulting a backend.
    pub fn new(query: &str, limit: u64, cursor: Option<Cursor>) -> Result<Self, Error> {
        let limit = u8::try_from(limit).map_err(|_| Error::InvalidLimit)?;
        if !(1..=PAGE_SIZE).contains(&usize::from(limit)) {
            return Err(Error::InvalidLimit);
        }
        Ok(Self {
            query: Query::parse(query)?,
            limit,
            cursor,
        })
    }

    /// Literal query, with original case and spacing.
    pub const fn query(&self) -> &Query {
        &self.query
    }

    /// Number of authorized records requested.
    pub const fn limit(&self) -> u8 {
        self.limit
    }

    /// The client may only return a previously issued handle unchanged.
    pub const fn cursor(&self) -> Option<Cursor> {
        self.cursor
    }
}

/// Contract profiles. Both match literal substrings without typo correction.
/// A ranked index may lag and omit current matches. No profile relaxes authority.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Capabilities {
    /// Current snapshot, ascending opaque identifiers.
    CurrentById,
    /// Eventually consistent candidates in provider relevance order.
    EventualRanked,
}

impl Capabilities {
    /// Client-visible ordering. This never names a provider.
    pub const fn ranking(self) -> &'static str {
        match self {
            Self::CurrentById => "id",
            Self::EventualRanked => "relevance",
        }
    }

    /// Candidate freshness only. Every returned name must be current.
    pub const fn freshness(self) -> &'static str {
        match self {
            Self::CurrentById => "current",
            Self::EventualRanked => "eventual",
        }
    }

    /// V1 syntax label. Expressions and wildcards are always literal data.
    pub const fn syntax(self) -> &'static str {
        "literal"
    }

    /// V1 has no fuzzy matching.
    pub const fn typo_tolerance(self) -> bool {
        false
    }
}

/// Object kind from the current authoritative record.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Kind {
    /// A named saved recipe.
    Recipe,
    /// A named collection.
    Collection,
}

/// Only these fields can leave the application after projection.
#[derive(Clone, Copy)]
pub struct Hit {
    /// Opaque workspace-wide identifier. Conveys no access rights.
    pub id: NonZeroU64,
    /// Currently authorized object class.
    pub kind: Kind,
    /// Exact current revision.
    pub revision: NonZeroU64,
    /// Explicitly approved nonsensitive title.
    pub title: Title,
}

/// Fixed capacity. No snippets, provider scores, totals, facets or raw cursors.
pub struct Page {
    hits: [Option<Hit>; PAGE_SIZE],
    limit: u8,
    next: Option<Cursor>,
}

impl Page {
    /// Start an empty page for one bounded request.
    pub const fn new(request: &Request) -> Self {
        Self {
            hits: [None; PAGE_SIZE],
            limit: request.limit(),
            next: None,
        }
    }

    /// Add a distinct, already authorized hit without exceeding the request.
    pub fn push(&mut self, hit: Hit) -> Result<(), Error> {
        if self.hits().any(|other| other.id == hit.id) {
            return Err(Error::Unavailable);
        }
        let slot = self
            .hits
            .iter_mut()
            .take(usize::from(self.limit))
            .find(|slot| slot.is_none())
            .ok_or(Error::Unavailable)?;
        *slot = Some(hit);
        Ok(())
    }

    /// Visible records in declared order.
    pub fn hits(&self) -> impl Iterator<Item = &Hit> {
        self.hits.iter().flatten()
    }

    /// Attach once, only when an additional visible record exists.
    pub fn continue_with(&mut self, handle: Cursor) -> Result<(), Error> {
        if self.next.is_some() || self.hits().count() != usize::from(self.limit) {
            return Err(Error::Unavailable);
        }
        self.next = Some(handle);
        Ok(())
    }

    /// Absent unless another authorized match was observed.
    pub const fn next(&self) -> Option<Cursor> {
        self.next
    }
}

/// Application-facing service for an authenticated host. All implementations
/// must consult current authority, including on continuation. No browser key.
pub trait SearchService {
    /// Selected profile, advertised before starting a search.
    fn capabilities(&self) -> Capabilities;

    /// Return one bounded page or fail without partial results.
    fn search(&self, actor: Actor, request: Request) -> impl Future<Output = Result<Page, Error>>;
}
