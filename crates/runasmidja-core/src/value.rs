//! Values shared by the engine and its clients.
use core::num::NonZeroU32;

/// A request identity in one host session. This grants no authority.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Hash)]
pub struct RunId(NonZeroU32);

/// The workspace revision to which a request or result belongs.
#[derive(Clone, Copy, Debug, Eq, PartialEq, Hash)]
pub struct Generation(NonZeroU32);

macro_rules! identity {
    ($name:ident) => {
        impl $name {
            /// Reject the zero sentinel.
            pub const fn new(value: u32) -> Result<Self, Error> {
                match NonZeroU32::new(value) {
                    Some(number) => Ok(Self(number)),
                    None => Err(Error::ZeroId),
                }
            }

            /// Return the exact wire value.
            pub const fn get(self) -> u32 {
                self.0.get()
            }

            /// Advance within this session without reusing an old identity.
            pub const fn next(self) -> Result<Self, Error> {
                match self.get().checked_add(1) {
                    Some(next) => Self::new(next),
                    None => Err(Error::Overflow),
                }
            }
        }
    };
}

identity!(RunId);
identity!(Generation);

/// Absolute byte position. Logical offsets may exceed a single address space.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq, Ord, PartialOrd, Hash)]
pub struct Offset(u64);

impl Offset {
    /// Construct a logical byte position.
    pub const fn new(position: u64) -> Self {
        Self(position)
    }

    /// Return the exact logical position.
    pub const fn get(self) -> u64 {
        self.0
    }

    /// Reject indexing a logical position outside the native address width.
    pub fn to_index(self) -> Result<usize, Error> {
        usize::try_from(self.0).map_err(|_| Error::Overflow)
    }

    /// Add a byte count without truncating or wrapping.
    pub const fn advance(self, bytes: u64) -> Result<Self, Error> {
        match self.0.checked_add(bytes) {
            Some(next) => Ok(Self(next)),
            None => Err(Error::Overflow),
        }
    }
}

/// The representation crossing a typed port.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[non_exhaustive]
pub enum ValueKind {
    /// Arbitrary octets, including empty and non-text input.
    Bytes,
    /// Text whose UTF-8 validity has been established.
    Utf8,
}

/// Stable error categories with no payload, credentials or provider text.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[non_exhaustive]
pub enum Error {
    /// A zero run or generation identifier was supplied.
    ZeroId,
    /// An offset, counter or conversion exceeded its representation.
    Overflow,
    /// Cumulative source size would exceed the admitted limit.
    InputLimit,
    /// Cumulative result size would exceed the admitted limit.
    OutputLimit,
    /// A single offered window was too large.
    WindowLimit,
    /// Insufficient capacity for a live reservation.
    StateLimit,
    /// Work credit exhausted.
    WorkLimit,
    /// Progress contradicts a window, an EOF declaration or a status.
    InvalidProgress,
    /// The host cancelled the run at a step boundary.
    Cancelled,
    /// The stream has already finished, failed or been abandoned.
    Closed,
}
