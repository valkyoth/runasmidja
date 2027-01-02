//! Application-level operations. No framework, SDK, database or transport types.
#![no_std]
#![forbid(unsafe_code)]

/// Offline operation lookup and access checks for saved metadata.
pub mod search;

use runasmidja_api_model::{
    Code, Generation, OperationId, Problem, Receipt, Recipe, Request, Revision, RunId, SCHEMA,
};
use runasmidja_core::{Error, seed};
use runasmidja_engine::{DecodeError, HEX_CAPACITY, decode_hex};
use runasmidja_kernel::hex;

/// The supported local recipe, identified independently of the schema.
pub fn hex_recipe() -> Result<Recipe<'static>, Code> {
    Ok(Recipe {
        operation: OperationId::parse(hex::ID)?,
        revision: Revision::new(hex::REVISION)?,
    })
}

/// Supported local behavior. No networking, storage or secret resolution.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Capabilities {
    /// Control envelope version.
    pub schema: u32,
    /// Only executable operation revision in this profile.
    pub operation: Recipe<'static>,
    /// Maximum input bytes for one run.
    pub input_limit: usize,
    /// Largest possible output from this operation.
    pub output_limit: usize,
    /// Supervisor time budget in milliseconds.
    pub deadline_ms: u32,
}

/// A metadata-only explanation. It holds no input or execution authority.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Plan {
    /// Exact supported operation and limits.
    pub capabilities: Capabilities,
    /// Whether execution requires an upload.
    pub upload: bool,
    /// Whether execution automatically saves the result.
    pub persist: bool,
}

/// Approval by the trusted local host, bound to immutable input and a single
/// request. A recipe parser cannot carry or deserialize it. Remote services
/// must use their own authenticated, scoped authority.
///
/// ```compile_fail
/// fn repeat(approval: runasmidja_application::LocalApproval<'_>) {
///     let second = approval.clone();
/// }
/// ```
#[must_use]
pub struct LocalApproval<'a> {
    request: Request<'a>,
    input: &'a [u8],
}

impl<'a> LocalApproval<'a> {
    /// Only call following an explicit user action in this local host.
    /// Calling code is trusted. This is not a user authentication mechanism.
    pub const fn approve(request: Request<'a>, input: &'a [u8]) -> Self {
        Self { request, input }
    }
}

/// Application commands for the bounded local execution profile.
pub trait EngineClient {
    /// List this client's supported operation and resource limits.
    fn capabilities(&self) -> Result<Capabilities, Problem>;
    /// Check only a draft's operation and revision. Never reads a payload.
    fn validate(&self, recipe: Recipe<'_>) -> Result<(), Problem>;
    /// Explain an eligible draft without approving or executing it.
    fn explain(&self, recipe: Recipe<'_>) -> Result<Plan, Problem>;
    /// Consume explicit local approval, check the exact request and publish
    /// only the produced prefix. On error the entire destination is unchanged.
    fn run(
        &self,
        request: Request<'_>,
        approval: Option<LocalApproval<'_>>,
        destination: &mut [u8],
    ) -> Result<Receipt, Problem>;
}

/// Deterministic local execution. The calling host supervises the deadline.
pub struct LocalEngine;

impl EngineClient for LocalEngine {
    fn capabilities(&self) -> Result<Capabilities, Problem> {
        Ok(Capabilities {
            schema: SCHEMA,
            operation: hex_recipe()?,
            input_limit: seed::INPUT,
            output_limit: HEX_CAPACITY,
            deadline_ms: seed::DEADLINE_MS,
        })
    }

    fn validate(&self, recipe: Recipe<'_>) -> Result<(), Problem> {
        let installed = hex_recipe()?;
        if recipe.operation != installed.operation {
            return Err(Code::Operation.into());
        }
        match runasmidja_operation::bind(recipe, &[])? {
            runasmidja_operation::Instruction::DecodeHex => Ok(()),
            _ => Err(Code::Operation.into()),
        }
    }

    fn explain(&self, recipe: Recipe<'_>) -> Result<Plan, Problem> {
        self.validate(recipe)?;
        Ok(Plan {
            capabilities: self.capabilities()?,
            upload: false,
            persist: false,
        })
    }

    fn run(
        &self,
        request: Request<'_>,
        approval: Option<LocalApproval<'_>>,
        destination: &mut [u8],
    ) -> Result<Receipt, Problem> {
        let grant = approval
            .filter(|grant| grant.request == request)
            .ok_or(Code::Denied)?;
        self.validate(request.recipe)?;
        let counts = decode_hex(grant.input, destination).map_err(classify)?;
        Ok(Receipt {
            run: request.run,
            generation: request.generation,
            counts,
        })
    }
}

fn classify(error: DecodeError) -> Problem {
    match error {
        DecodeError::InvalidDigit(at) => Problem {
            code: Code::InvalidDigit,
            offset: Some(at),
        },
        DecodeError::MissingDigit(at) => Problem {
            code: Code::MissingDigit,
            offset: Some(at),
        },
        DecodeError::Contract(
            Error::InputLimit
            | Error::OutputLimit
            | Error::WorkLimit
            | Error::StateLimit
            | Error::WindowLimit,
        ) => Code::Limit.into(),
        _ => Code::Failed.into(),
    }
}

/// Build a local seed request with checked host identifiers. The caller must
/// separately supply approval and input to `EngineClient::run`.
pub fn hex_request(run: u32, generation: u32) -> Result<Request<'static>, Problem> {
    Ok(Request {
        run: RunId::new(run).map_err(|_| Code::Malformed)?,
        generation: Generation::new(generation).map_err(|_| Code::Malformed)?,
        recipe: hex_recipe()?,
    })
}
