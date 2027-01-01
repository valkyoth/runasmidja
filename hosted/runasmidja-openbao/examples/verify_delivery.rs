//! Private test witness. No request server, secret output or persistent storage.
#![forbid(unsafe_code)]

use openbao_sdk::sanitization::SecretBytes;
use runasmidja_openbao::{FixtureStore, Grant};
use runasmidja_ports::secrets::{Purpose, Refused, SecretRef, SecretStore};
use std::io::{self, Read};
use std::num::NonZeroU16;
use std::process::ExitCode;

fn field<const N: usize>(input: &mut impl Read) -> Result<[u8; N], Refused> {
    let mut buffer = [0; N];
    input.read_exact(&mut buffer).map_err(|_| Refused)?;
    Ok(buffer)
}

fn purpose(byte: u8) -> Result<Purpose, Refused> {
    match byte {
        1 => Ok(Purpose::PostgresScramSha256),
        2 => Ok(Purpose::ValkeyAcl),
        3 => Ok(Purpose::RegistryRead),
        _ => Err(Refused),
    }
}

fn run() -> Result<u8, Refused> {
    let mut args = std::env::args_os().skip(1);
    let port = args
        .next()
        .and_then(|value| value.to_str()?.parse::<NonZeroU16>().ok())
        .ok_or(Refused)?;
    if args.next().is_some() {
        return Err(Refused);
    }
    let mut input = io::stdin().lock();
    let [authorized, requested] = field(&mut input)?;
    let workspace = u32::from_be_bytes(field(&mut input)?);
    let version = u32::from_be_bytes(field(&mut input)?);
    let budget = u32::from_be_bytes(field(&mut input)?);
    let request = SecretRef::new(workspace, purpose(requested)?, version)?;
    let mut expected = SecretBytes::<64>::zeroed();
    expected
        .try_transform(|buffer| input.read_exact(buffer))
        .map_err(|_| Refused)?;
    let grant = Grant::read(input).map_err(|_| Refused)?;
    let store = match authorized {
        4 => FixtureStore::rotating_registry(grant, port, 1, budget)?,
        5 => FixtureStore::rotating_registry(grant, port, 2, budget)?,
        _ => FixtureStore::authorized(grant, port, purpose(authorized)?, budget)?,
    };
    let runtime = tokio::runtime::Builder::new_current_thread()
        .enable_io()
        .enable_time()
        .build()
        .map_err(|_| Refused)?;
    let mut called = false;
    let result = runtime.block_on(store.deliver(request, |value| {
        called = true;
        value.expose_to(|bytes| {
            if expected.constant_time_eq(bytes) {
                Ok(())
            } else {
                Err(Refused)
            }
        })
    }));
    Ok(match result {
        Ok(receipt) if called && receipt.matches(request) && receipt.remaining_ms() > 0 => 0,
        Err(Refused) if !called => 1,
        _ => 3,
    })
}

fn main() -> ExitCode {
    std::panic::set_hook(Box::new(|_| {}));
    ExitCode::from(run().unwrap_or(2))
}
