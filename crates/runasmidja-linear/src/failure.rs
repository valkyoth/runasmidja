use runasmidja_api_model::Code;
use runasmidja_core::{Error, Offset};
use runasmidja_kernel::{bytes::TextError, hex::DecodeError};
use runasmidja_recipe::CompileError;

/// A stable diagnostic with no input, argument or intermediate bytes.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Failure {
    /// Public category.
    pub code: Code,
    /// Offending zero-based step when known.
    pub step: Option<usize>,
    /// Absolute byte index in that step's input, when known.
    pub offset: Option<Offset>,
}

impl Failure {
    pub(crate) fn at(mut self, index: usize) -> Self {
        self.step = Some(index);
        self
    }

    fn byte(code: Code, at: Offset) -> Self {
        Self {
            code,
            step: None,
            offset: Some(at),
        }
    }
}

impl From<Code> for Failure {
    fn from(code: Code) -> Self {
        Self {
            code,
            step: None,
            offset: None,
        }
    }
}

impl From<Error> for Failure {
    fn from(error: Error) -> Self {
        match error {
            Error::Cancelled => Code::Cancelled.into(),
            Error::InputLimit
            | Error::OutputLimit
            | Error::WorkLimit
            | Error::WindowLimit
            | Error::StateLimit => Code::Limit.into(),
            _ => Code::Failed.into(),
        }
    }
}

impl From<CompileError> for Failure {
    fn from(error: CompileError) -> Self {
        match error {
            CompileError::Steps => Code::Malformed.into(),
            CompileError::Argument(i) => Self::from(Code::Malformed).at(i),
            CompileError::Operation(i) => Self::from(Code::Operation).at(i),
            CompileError::Revision(i) => Self::from(Code::Revision).at(i),
            CompileError::Work(i) => Self::from(Code::Limit).at(i),
            CompileError::Length(i) => Self::from(Code::Range).at(i),
            CompileError::Type(i) => Self::from(Code::Type).at(i),
            CompileError::Allocation => Code::Limit.into(),
            CompileError::Limit(error) => error.into(),
            _ => Code::Failed.into(),
        }
    }
}

impl From<DecodeError> for Failure {
    fn from(error: DecodeError) -> Self {
        match error {
            DecodeError::InvalidDigit(at) => Self::byte(Code::InvalidDigit, at),
            DecodeError::MissingDigit(at) => Self::byte(Code::MissingDigit, at),
            DecodeError::Contract(e) => e.into(),
            _ => Code::Failed.into(),
        }
    }
}

impl From<TextError> for Failure {
    fn from(error: TextError) -> Self {
        match error {
            TextError::Invalid(at) => Self::byte(Code::InvalidUtf8, at),
            TextError::Contract(e) => e.into(),
        }
    }
}
