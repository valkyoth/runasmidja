//! Std-only operator selection for search contract qualification.
//! No backend connections, credentials or automatic fallback.
#![forbid(unsafe_code)]

use runasmidja_application::search::{Authority, Bookmark, Search};
use runasmidja_ports::search::{Actor, Capabilities, Error, Request};

/// Select an exact, compiled contract profile. The optional profile enables
/// fixture tests only. Neither choice announces a running service.
pub fn select(name: &str) -> Result<Capabilities, Error> {
    match name {
        "repository" => Ok(Capabilities::CurrentById),
        #[cfg(feature = "meilisearch-contract")]
        "meilisearch" => Ok(Capabilities::EventualRanked),
        _ => Err(Error::Unsupported),
    }
}

/// Check the configured profile against the live snapshot before querying.
/// Unavailable modes must not switch the application to a different provider.
pub fn begin<'a, A: Authority>(
    name: &str,
    authority: &'a A,
    actor: Actor,
    request: Request,
    previous: Option<&'a Bookmark>,
) -> Result<Search<'a, A>, Error> {
    let selected = select(name)?;
    let search = Search::begin(authority, actor, request, previous)?;
    if selected != search.profile() {
        return Err(Error::Unavailable);
    }
    Ok(search)
}
