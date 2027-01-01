//! Private TLS-only loopback adapter. No transport types are part of the application API.
//!
//! The trusted parent owns endpoint selection, the scoped grant, delivery and the
//! outer deadline. This adapter cannot mint credentials or access operator APIs.
#![forbid(unsafe_code)]

use openbao_sdk::{
    Authenticated, Certificate, Client, OpenBaoCompatibilityPolicy, OpenBaoCompatibilityPolicyKind,
    OpenBaoCompatibilityStatus, OpenBaoConfig, OpenBaoVersion, SecretString, TlsBackend,
};
use std::num::NonZeroU16;
use std::time::Duration;

mod handoff;
mod references;
mod rotation;

pub use references::FixtureStore;

const SERVER: OpenBaoVersion = OpenBaoVersion::new(2, 7, 4);
const MAX_TOKEN: usize = 4096;
const MAX_ANCHOR: usize = 8192;

/// Failure categories safe for operator diagnostics. No SDK errors cross this boundary.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Failure {
    /// Invalid handoff, anchor or process configuration.
    Configuration,
    /// The peer did not prove the admitted server profile.
    Incompatible,
    /// An authenticated request received HTTP 403.
    Denied,
    /// Transport, protocol, service or runtime failure.
    Unavailable,
}

/// A single-use private handoff. Intentionally no Debug, Display, serialization or cloning.
pub struct Grant {
    anchor: Vec<u8>,
    token: SecretString,
}

impl Grant {
    async fn connect(self, port: NonZeroU16) -> Result<Client<Authenticated>, Failure> {
        check_environment()?;
        let root = Certificate::from_der(&self.anchor).map_err(|_| Failure::Configuration)?;
        let config = config(port, root).map_err(|_| Failure::Configuration)?;
        let client = Client::from_config(config).map_err(|_| Failure::Configuration)?;
        if client.tls_backend() != TlsBackend::Rustls {
            return Err(Failure::Configuration);
        }
        // Only a token-free health request is possible until this check succeeds.
        let report = client
            .compatibility_report()
            .await
            .map_err(|error| match error {
                openbao_sdk::Error::OpenBaoVersionMismatch { .. }
                | openbao_sdk::Error::UnknownOpenBaoVersion(_)
                | openbao_sdk::Error::UnsupportedOpenBaoVersion(_) => Failure::Incompatible,
                _ => Failure::Unavailable,
            })?;
        if report.policy() != Some(OpenBaoCompatibilityPolicyKind::Exact)
            || report.status() != OpenBaoCompatibilityStatus::Verified
            || report.detected_version() != Some(SERVER)
            || report.profile_version() != Some(SERVER)
        {
            return Err(Failure::Incompatible);
        }
        client
            .try_with_token(self.token)
            .map_err(|_| Failure::Configuration)
    }

    /// Check compatibility, then revoke only this grant at the trusted loopback service.
    pub async fn revoke(self, port: NonZeroU16) -> Result<(), Failure> {
        let client = self.connect(port).await?;
        client.token().revoke_self().await.map_err(classify)?;
        Ok(())
    }
}

// Even with reqwest default features disabled its HTTP transport consults
// process proxy settings. Do not mutate global environment from a library.
fn check_environment() -> Result<(), Failure> {
    for name in [
        "SSLKEYLOGFILE",
        "ALL_PROXY",
        "all_proxy",
        "HTTP_PROXY",
        "http_proxy",
        "HTTPS_PROXY",
        "https_proxy",
    ] {
        if std::env::var_os(name).is_some() {
            return Err(Failure::Configuration);
        }
    }
    Ok(())
}

fn config(port: NonZeroU16, root: Certificate) -> openbao_sdk::Result<OpenBaoConfig> {
    OpenBaoConfig::new(format!("https://127.0.0.1:{port}"))?
        .compatibility_policy(OpenBaoCompatibilityPolicy::exact(SERVER)?)
        .only_root_certificates(vec![root])?
        .connect_timeout(Duration::from_secs(2))?
        .timeout(Duration::from_secs(4))?
        .max_auth_token_bytes(MAX_TOKEN)?
        .max_request_bytes(4096)?
        .max_response_bytes(16384)
}

fn classify(error: openbao_sdk::Error) -> Failure {
    if error.is_forbidden() {
        Failure::Denied
    } else {
        Failure::Unavailable
    }
}
