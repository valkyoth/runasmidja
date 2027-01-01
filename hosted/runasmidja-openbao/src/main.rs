//! Local TLS qualification child. Only the public loopback port is an argument.
#![forbid(unsafe_code)]

use runasmidja_openbao::{Failure, Grant};
use std::{io, num::NonZeroU16, process::ExitCode};

fn run() -> Result<(), Failure> {
    let mut args = std::env::args_os().skip(1);
    let port = args
        .next()
        .and_then(|value| value.to_str()?.parse::<NonZeroU16>().ok())
        .ok_or(Failure::Configuration)?;
    if args.next().is_some() || std::env::var_os("SSLKEYLOGFILE").is_some() {
        return Err(Failure::Configuration);
    }
    let grant = Grant::read(io::stdin().lock())?;
    let runtime = tokio::runtime::Builder::new_current_thread()
        .enable_io()
        .enable_time()
        .build()
        .map_err(|_| Failure::Unavailable)?;
    runtime.block_on(grant.revoke(port))
}

fn main() -> ExitCode {
    // No SDK, UI or secret-bearing data is ever printed, including rejected responses.
    std::panic::set_hook(Box::new(|_| {}));
    ExitCode::from(match run() {
        Ok(()) => 0,
        Err(Failure::Configuration) => 2,
        Err(Failure::Incompatible) => 3,
        Err(Failure::Denied) => 4,
        Err(Failure::Unavailable) => 5,
    })
}
