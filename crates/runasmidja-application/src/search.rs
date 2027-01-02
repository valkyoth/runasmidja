//! Local lookup has no service dependency. For saved objects, the host obtains
//! a current authority snapshot, then supplies only bounded candidate identities.
//! A continuation is a lookup hint. Every page repeats authorization.
use core::num::NonZeroU64;
use runasmidja_api_model::Recipe;
use runasmidja_ports::search::{
    Actor, CANDIDATE_LIMIT, Capabilities, Cursor, Error, Hit, Kind, Page, Query, Request, Title,
};

mod fields;
pub use fields::saved_request;

/// First matching installed descriptor in build order. The numeric position
/// never crosses the public API or carries execution authority.
pub fn local_index(query: &Query) -> Option<usize> {
    runasmidja_operation::CATALOGUE.iter().position(|row| {
        query.matches(row.id)
            || query.matches(row.title)
            || row.aliases.iter().any(|field| query.matches(field))
    })
}

/// Resolve trusted metadata without inspecting any payload or running it.
/// Each execution profile separately checks its own supported subset.
pub fn find_local(query: &Query) -> Result<Option<Recipe<'static>>, Error> {
    local_index(query)
        .map(|i| {
            runasmidja_operation::CATALOGUE
                .get(i)
                .ok_or(Error::Unavailable)?
                .recipe()
                .map_err(|_| Error::Unavailable)
        })
        .transpose()
}

/// Complete provider projection. No titles or other display values from the index.
#[derive(Clone, Copy, Eq, PartialEq)]
pub struct Candidate {
    /// Tenant selected by the server.
    pub workspace: NonZeroU64,
    /// Identifier shared across object kinds within a workspace.
    pub id: NonZeroU64,
    /// The indexed revision. A stale hit is dropped, never upgraded implicitly.
    pub revision: NonZeroU64,
}

/// Required classification for exactly this revision.
#[derive(Clone, Copy, Eq, PartialEq)]
pub enum Sensitivity {
    /// Awaiting review. Suppress this record.
    Unknown,
    /// Excluded regardless of any publication flag.
    Sensitive,
    /// Eligible for explicit approval.
    Nonsensitive,
}

/// Current metadata from an authoritative read. Do not populate from an index.
#[derive(Clone, Copy)]
pub struct Record<'a> {
    /// Principal and workspace whose access was checked.
    pub actor: Actor,
    /// Object coordinates and authoritative revision.
    pub object: Candidate,
    /// Read authorization on this object, independent of workspace membership.
    pub readable: bool,
    /// Explicit publication approval for this exact revision.
    pub approved: bool,
    /// Independent review of the metadata itself.
    pub sensitivity: Sensitivity,
    /// Current object type.
    pub kind: Kind,
    /// Current display name only. Invalid names have no projection.
    pub title: &'a str,
}

impl Record<'_> {
    fn project(&self, actor: Actor, candidate: Candidate, query: &Query) -> Option<Hit> {
        if actor != self.actor
            || candidate != self.object
            || !self.readable
            || !self.approved
            || self.sensitivity != Sensitivity::Nonsensitive
            || !query.matches(self.title)
        {
            return None;
        }
        Some(Hit {
            id: candidate.id,
            revision: candidate.revision,
            kind: self.kind,
            title: Title::parse(self.title)?,
        })
    }
}

/// Non-reusable versions supplied by the trusted host, independent of client fields.
#[derive(Clone, Copy, Eq, PartialEq)]
pub struct Snapshot {
    /// Changes on permission, membership, metadata or publication changes.
    pub authority: NonZeroU64,
    /// Changes on backend replacement, index update or reorder.
    pub index: NonZeroU64,
    /// The selected behavior for this request.
    pub profile: Capabilities,
}

/// A trusted view of the current authorization transaction. Adapters may batch
/// reads, but must revalidate live membership and versions before publication.
pub trait Authority {
    /// Refuse missing membership or unavailable authority. Never rely on cached ACLs.
    fn snapshot(&self, actor: Actor) -> Result<Snapshot, Error>;

    /// Read authoritative metadata by scoped ID. Missing and deleted records
    /// return None. Failure to consult authority aborts the entire page.
    fn current(&self, actor: Actor, id: NonZeroU64) -> Result<Option<Record<'_>>, Error>;
}

#[derive(Clone, Copy, Eq, PartialEq)]
struct Binding {
    actor: Actor,
    snapshot: Snapshot,
    query: Query,
    limit: u8,
}

type Visible = [Option<(NonZeroU64, NonZeroU64)>; CANDIDATE_LIMIT];

/// Host-only, short-lived continuation state. A client sees only its handle.
/// Volatile state includes the query. Never log, serialize or put it in a cache.
pub struct Bookmark {
    handle: Cursor,
    binding: Binding,
    visible: Visible,
    skip: usize,
}

/// A single authenticated request, checked before any provider query.
pub struct Search<'a, A> {
    authority: &'a A,
    request: Request,
    binding: Binding,
    previous: Option<&'a Bookmark>,
}

impl<'a, A: Authority> Search<'a, A> {
    /// Bind an already authenticated scope and the result of a trusted handle
    /// lookup. Unknown handles and mismatched continuations never start a query.
    pub fn begin(
        authority: &'a A,
        actor: Actor,
        request: Request,
        previous: Option<&'a Bookmark>,
    ) -> Result<Self, Error> {
        let binding = Binding {
            actor,
            snapshot: authority.snapshot(actor).map_err(|_| Error::Unavailable)?,
            query: *request.query(),
            limit: request.limit(),
        };
        match (request.cursor(), previous) {
            (None, None) => {}
            (Some(cursor), Some(mark)) if mark.handle == cursor && mark.binding == binding => {}
            _ => return Err(Error::Restart),
        }
        Ok(Self {
            authority,
            request,
            binding,
            previous,
        })
    }

    /// Profile bound at admission. A host must match its configured adapter.
    pub const fn profile(&self) -> Capabilities {
        self.binding.snapshot.profile
    }

    /// Check the entire bounded window, including rows after the visible page.
    /// The host reserves a fresh opaque handle only for an extra authorized hit.
    /// Store the returned bookmark before releasing a page with a continuation.
    pub fn project(
        self,
        candidates: &[Candidate],
        issue: impl FnOnce() -> Result<Cursor, Error>,
    ) -> Result<(Page, Option<Bookmark>), Error> {
        if candidates.len() > CANDIDATE_LIMIT {
            return Err(Error::Unavailable);
        }
        let Binding {
            actor,
            snapshot,
            query,
            limit,
        } = self.binding;
        let skip = self.previous.map_or(0, |mark| mark.skip);
        let end = skip.checked_add(usize::from(limit)).ok_or(Error::Restart)?;
        let mut page = Page::new(&self.request);
        let mut visible = [None; CANDIDATE_LIMIT];
        let mut seen = 0;
        let mut last_id = None;
        for &candidate in candidates {
            if candidate.workspace != actor.workspace {
                continue;
            }
            let record = self
                .authority
                .current(actor, candidate.id)
                .map_err(|_| Error::Unavailable)?;
            let Some(hit) = record.and_then(|row| row.project(actor, candidate, &query)) else {
                continue;
            };
            let key = Some((hit.id, hit.revision));
            if visible.contains(&key) {
                continue;
            }
            if visible.iter().flatten().any(|&(id, _)| id == hit.id) {
                return Err(Error::Unavailable);
            }
            if snapshot.profile == Capabilities::CurrentById
                && last_id.is_some_and(|id| id >= hit.id)
            {
                return Err(Error::Unavailable);
            }
            last_id = Some(hit.id);
            *visible.get_mut(seen).ok_or(Error::Unavailable)? = key;
            if (skip..end).contains(&seen) {
                page.push(hit)?;
            }
            seen += 1;
        }
        // Even a provider that reorders results without advancing its watermark
        // cannot cause a continuation to repeat or silently skip a visible hit.
        if self.previous.is_some_and(|mark| mark.visible != visible) {
            return Err(Error::Restart);
        }
        let next = if seen > end {
            let handle = issue().map_err(|_| Error::Unavailable)?;
            if self.request.cursor() == Some(handle) {
                return Err(Error::Unavailable);
            }
            page.continue_with(handle)?;
            Some(Bookmark {
                handle,
                binding: self.binding,
                visible,
                skip: end,
            })
        } else {
            None
        };
        if self.authority.snapshot(actor) != Ok(snapshot) {
            return Err(Error::Unavailable);
        }
        Ok((page, next))
    }
}
