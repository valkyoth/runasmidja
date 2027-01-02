use runasmidja_core::Offset;

/// Stable categories. Implementations never transmit raw host diagnostics.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[non_exhaustive]
pub enum Code {
    /// Field set, type, syntax or encoding was invalid.
    Malformed,
    /// The envelope version is unsupported.
    Schema,
    /// An offset, length or end position was out of range.
    Range,
    /// The operation ID is unknown to the selected client.
    Operation,
    /// The requested operation semantics are unavailable.
    Revision,
    /// Local approval is absent or for a different request.
    Denied,
    /// An input, output or processing budget was exceeded.
    Limit,
    /// A non-hexadecimal byte was supplied.
    InvalidDigit,
    /// A final hex digit has no partner.
    MissingDigit,
    /// A step needs an explicitly different representation.
    Type,
    /// An input is not strict UTF-8.
    InvalidUtf8,
    /// A host cancelled execution before publication.
    Cancelled,
    /// The operation stopped without a safe result.
    Failed,
}

impl Code {
    /// Exact wire token. Clients should localize their own display strings.
    pub const fn token(self) -> &'static str {
        match self {
            Self::Malformed => "malformed",
            Self::Schema => "unsupported_schema",
            Self::Range => "out_of_range",
            Self::Operation => "unknown_operation",
            Self::Revision => "unsupported_revision",
            Self::Denied => "approval_required",
            Self::Limit => "limit_exceeded",
            Self::InvalidDigit => "invalid_digit",
            Self::MissingDigit => "missing_digit",
            Self::Type => "incompatible_type",
            Self::InvalidUtf8 => "invalid_utf8",
            Self::Cancelled => "cancelled",
            Self::Failed => "execution_failed",
        }
    }
}

/// A safe error category with optional zero-based source byte location.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Problem {
    /// Stable classification.
    pub code: Code,
    /// Present only for byte-local errors.
    pub offset: Option<Offset>,
}

impl From<Code> for Problem {
    fn from(code: Code) -> Self {
        Self { code, offset: None }
    }
}
