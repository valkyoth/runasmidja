use super::Error;
use core::num::NonZeroU8;

/// Inclusive byte bound for each query and each title.
pub const TEXT_BYTES: usize = 128;

#[derive(Clone, Copy, Eq, PartialEq)]
struct Text {
    bytes: [u8; TEXT_BYTES],
    length: NonZeroU8,
}

impl Text {
    fn new(raw: &str) -> Option<Self> {
        // Bound before walking Unicode. Preserve literal spaces and case.
        if raw.len() > TEXT_BYTES
            || raw.chars().all(|c| c.is_whitespace() || c == '\u{2800}')
            || raw.chars().any(forbidden)
        {
            return None;
        }
        let mut bytes = [0; TEXT_BYTES];
        bytes.get_mut(..raw.len())?.copy_from_slice(raw.as_bytes());
        Some(Self {
            bytes,
            length: NonZeroU8::new(u8::try_from(raw.len()).ok()?)?,
        })
    }

    fn as_str(&self) -> &str {
        // Only constructed from complete, checked UTF-8. Never truncate a scalar.
        self.bytes
            .get(..usize::from(self.length.get()))
            .and_then(|bytes| core::str::from_utf8(bytes).ok())
            .unwrap_or_default()
    }
}

fn forbidden(c: char) -> bool {
    c.is_control()
        || matches!(c, '\u{ad}' | '\u{61c}' | '\u{200b}'..='\u{200f}'
        | '\u{2028}'..='\u{202e}' | '\u{2060}'..='\u{206f}' | '\u{feff}'
        | '\u{115f}'..='\u{1160}' | '\u{180e}' | '\u{3164}' | '\u{ffa0}'
        | '\u{fff9}'..='\u{fffb}'
        | '\u{e0000}'..='\u{e007f}')
}

/// Checked literal text. No Debug implementation to avoid accidental logging.
///
/// ```compile_fail
/// use runasmidja_ports::search::Query;
/// fn log(query: Query) { println!("{query:?}"); }
/// ```
#[derive(Clone, Copy, Eq, PartialEq)]
pub struct Query(Text);

impl Query {
    /// Reject blank, control-bearing or oversized terms.
    pub fn parse(raw: &str) -> Result<Self, Error> {
        Text::new(raw).map(Self).ok_or(Error::InvalidQuery)
    }

    /// Exact text for a trusted adapter. Never interpolate in a provider expression.
    pub fn as_str(&self) -> &str {
        self.0.as_str()
    }

    /// Literal substring within a bounded field. ASCII case-insensitive,
    /// otherwise exact UTF-8. No interpretation of wildcard or filter syntax.
    pub fn matches(&self, field: &str) -> bool {
        let pattern = self.as_str().as_bytes();
        !pattern.is_empty()
            && field.len() <= TEXT_BYTES
            && field
                .as_bytes()
                .windows(pattern.len())
                .any(|part| part.eq_ignore_ascii_case(pattern))
    }
}

/// A bounded display name. Syntax checking alone never grants publication.
#[derive(Clone, Copy)]
pub struct Title(Text);

impl Title {
    /// Invalid names have no projection. Always render valid names as inert text.
    pub fn parse(raw: &str) -> Option<Self> {
        Text::new(raw).map(Self)
    }

    /// The exact title from the authorized revision.
    pub fn as_str(&self) -> &str {
        self.0.as_str()
    }
}

/// An opaque lookup handle. Syntax validation does not authenticate a handle.
///
/// ```compile_fail
/// use runasmidja_ports::search::Cursor;
/// fn log(cursor: Cursor) { println!("{cursor:?}"); }
/// ```
#[derive(Clone, Copy, Eq, PartialEq)]
pub struct Cursor([u8; 32]);

impl Cursor {
    /// Accept exactly 32 URL-safe ASCII characters without padding.
    pub fn parse(raw: &str) -> Result<Self, Error> {
        let bytes: [u8; 32] = raw.as_bytes().try_into().map_err(|_| Error::Restart)?;
        if !bytes
            .iter()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
        {
            return Err(Error::Restart);
        }
        Ok(Self(bytes))
    }

    /// Transport unchanged. No decoding as a backend token or offset.
    pub const fn as_bytes(&self) -> &[u8; 32] {
        &self.0
    }
}
