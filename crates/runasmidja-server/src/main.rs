//! Loopback-only development health probe. Not a product HTTP server.
#![forbid(unsafe_code)]
mod deadline;
mod probe;

use std::io::{Read, Write};
use std::net::{Ipv4Addr, TcpListener};
use std::time::{Duration, Instant};

fn main() -> std::io::Result<()> {
    let port = match std::env::args().nth(1) {
        Some(value) => value.parse::<u16>().map_err(|_| {
            std::io::Error::new(std::io::ErrorKind::InvalidInput, "invalid probe port")
        })?,
        None => 18080,
    };
    let address = match std::env::args().nth(2).as_deref() {
        None => Ipv4Addr::LOCALHOST,
        Some("--container") => Ipv4Addr::UNSPECIFIED,
        Some(_) => {
            return Err(std::io::Error::new(
                std::io::ErrorKind::InvalidInput,
                "invalid probe mode",
            ));
        }
    };
    let listener = TcpListener::bind((address, port))?;
    println!("Runasmidja development probe on {}", listener.local_addr()?);
    std::io::stdout().flush()?;
    for connection in listener.incoming() {
        let Ok(mut stream) = connection else { continue };
        let end = Instant::now() + Duration::from_secs(2);
        let mut buffer = [0_u8; 4096];
        let result = deadline::read_request(
            &mut buffer,
            || end.saturating_duration_since(Instant::now()),
            |out, remaining| {
                stream.set_read_timeout(Some(remaining))?;
                stream.read(out)
            },
        );
        if let Ok(used) = result {
            let remaining = end.saturating_duration_since(Instant::now());
            if !remaining.is_zero() && stream.set_write_timeout(Some(remaining)).is_ok() {
                let _ = stream.write_all(probe::response(&buffer[..used]));
            }
        }
    }
    Ok(())
}
