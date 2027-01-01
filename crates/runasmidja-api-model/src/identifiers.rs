use crate::Code;
use core::{fmt, num::NonZeroU32};

/// Nonzero semantic revision, independent of transport version.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Hash)]
pub struct Revision(NonZeroU32);

impl Revision {
    /// Constant for the first supported revision.
    pub const FIRST: Self = Self(NonZeroU32::MIN);

    /// Reject the zero sentinel.
    pub fn new(number: u32) -> Result<Self, Code> {
        NonZeroU32::new(number).map(Self).ok_or(Code::Malformed)
    }

    /// Integer representation for the wire.
    pub const fn get(self) -> u32 {
        self.0.get()
    }
}

/// Namespaced operation token. Syntax conveys no registration or authority.
#[derive(Clone, Copy, Eq, PartialEq, Hash)]
pub struct OperationId<'a>(&'a str);

impl<'a> OperationId<'a> {
    /// Dotted lowercase names with letters, digits and internal hyphens.
    pub fn parse(token: &'a str) -> Result<Self, Code> {
        let bytes = token.as_bytes();
        if bytes.len() > 64
            || !bytes.contains(&b'.')
            || !bytes.split(|&b| b == b'.').all(|segment| {
                segment.first().is_some_and(u8::is_ascii_lowercase)
                    && !segment.ends_with(b"-")
                    && !segment.windows(2).any(|s| s == b"--")
                    && segment
                        .iter()
                        .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || *b == b'-')
            })
        {
            return Err(Code::Malformed);
        }
        Ok(Self(token))
    }

    /// Borrow the exact token.
    pub const fn as_str(self) -> &'a str {
        self.0
    }
}

impl fmt::Debug for OperationId<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("OperationId(..)")
    }
}

/// Opaque artifact token. A handle is neither a path nor a bearer credential.
#[derive(Clone, Copy, Eq, PartialEq, Hash)]
pub struct ArtifactId<'a>(&'a str);

impl<'a> ArtifactId<'a> {
    /// Up to 64 ASCII alphanumeric, dash and underscore bytes.
    pub fn parse(token: &'a str) -> Result<Self, Code> {
        if token.is_empty()
            || token.len() > 64
            || !token
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
        {
            return Err(Code::Malformed);
        }
        Ok(Self(token))
    }

    /// The transport token. Keep it out of diagnostics.
    pub const fn as_str(self) -> &'a str {
        self.0
    }
}

impl fmt::Debug for ArtifactId<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("ArtifactId(..)")
    }
}

macro_rules! reference {
    ($name:ident, $docs:literal) => {
        #[doc=$docs]
        #[derive(Clone, Copy, Eq, PartialEq, Hash)]
        pub struct $name {
            id: NonZeroU32,
            revision: Revision,
        }

        impl $name {
            /// Reserve a nonzero catalogue slot and version. This makes no trust decision.
            pub fn new(id: u32, revision: u32) -> Result<Self, Code> {
                Ok(Self {
                    id: NonZeroU32::new(id).ok_or(Code::Malformed)?,
                    revision: Revision::new(revision)?,
                })
            }

            /// Borrowed policy catalogues decide whether this pair is supported.
            pub const fn parts(self) -> (u32, u32) {
                (self.id.get(), self.revision.get())
            }
        }

        impl fmt::Debug for $name {
            fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
                f.write_str(concat!(stringify!($name), "(..)"))
            }
        }
    };
}

reference!(
    SuiteId,
    "A reviewed algorithm suite and its semantic revision."
);
reference!(
    ParameterId,
    "Parameter profile and revision within the chosen suite."
);
reference!(
    PurposeId,
    "Permitted use and revision, independent of algorithm selection."
);
reference!(
    KeyId,
    "An opaque key slot and its rotation version. Contains no key bytes."
);
reference!(
    PolicyId,
    "A policy slot and its version. The host checks rollback and authority."
);
