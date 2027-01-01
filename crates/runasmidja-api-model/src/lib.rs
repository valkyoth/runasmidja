//! Version-one control metadata for the Runasmidja application.
//!
//! A transport must preserve field multiplicity, integer types and decimal
//! strings before handing data here. This crate owns no JSON or HTTP types.
//!
//! The metadata types cannot substitute one policy role for another.
//!
//! ```compile_fail
//! use runasmidja_api_model::{SuiteId, KeyId};
//! fn select(id: SuiteId) -> KeyId { id }
//! ```
#![no_std]
#![forbid(unsafe_code)]

mod error;
mod identifiers;
mod wire;

pub use error::{Code, Problem};
pub use identifiers::{
    ArtifactId, KeyId, OperationId, ParameterId, PolicyId, PurposeId, Revision, SuiteId,
};
pub use runasmidja_core::{Counts, Generation, Offset, RunId};
pub use wire::{ArtifactRef, Field, Recipe, Scalar};

/// Version of the application envelope, independent of operation semantics.
pub const SCHEMA: u32 = 1;

/// One explicit invocation. Identifiers correlate responses within a session.
/// They never identify an authenticated principal or authorize a side effect.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Request<'a> {
    /// Local run within a session.
    pub run: RunId,
    /// Exact workspace generation being processed.
    pub generation: Generation,
    /// A single-step recipe, independent of input and authority.
    pub recipe: Recipe<'a>,
}

/// Successful local result. Only the produced prefix may be shown.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Receipt {
    /// Echoed local run.
    pub run: RunId,
    /// Echoed generation, checked before publication.
    pub generation: Generation,
    /// Completed input and output byte counts.
    pub counts: Counts,
}
