//! Loopback-only development health probe. Not a product HTTP server.
#![forbid(unsafe_code)]
mod deadline;
mod probe;

use std::ffi::OsString;
use std::io::{self, ErrorKind, Read, Write};
use std::net::{Ipv4Addr, TcpListener, TcpStream};
use std::time::{Duration, Instant};

fn bind_address(mut args: impl Iterator<Item = OsString>) -> io::Result<(Ipv4Addr, u16)> {
    let port = match args.next() {
        Some(value) => value
            .to_str()
            .and_then(|text| text.parse::<u16>().ok())
            .ok_or_else(|| io::Error::new(ErrorKind::InvalidInput, "invalid probe port"))?,
        None => 18080,
    };
    let address = match args.next() {
        None => Ipv4Addr::LOCALHOST,
        Some(mode) if mode == "--container" && args.next().is_none() => Ipv4Addr::UNSPECIFIED,
        Some(_) => {
            return Err(io::Error::new(
                ErrorKind::InvalidInput,
                "invalid probe mode",
            ));
        }
    };
    Ok((address, port))
}

fn handle(mut stream: TcpStream) -> io::Result<()> {
    let start = Instant::now();
    let remaining = || Duration::from_secs(2).saturating_sub(start.elapsed());
    let mut buffer = [0_u8; probe::MAX_REQUEST];
    let used = deadline::read_request(&mut buffer, remaining, |out, budget| {
        stream.set_read_timeout(Some(budget))?;
        stream.read(out)
    })?;
    deadline::write_response(
        probe::response(&buffer[..used]),
        remaining,
        |data, budget| {
            stream.set_write_timeout(Some(budget))?;
            stream.write(data)
        },
    )
}

fn main() -> io::Result<()> {
    let listener = TcpListener::bind(bind_address(std::env::args_os().skip(1))?)?;
    {
        let mut stdout = io::stdout().lock();
        writeln!(
            stdout,
            "Runasmidja development probe on {}",
            listener.local_addr()?
        )?;
        stdout.flush()?;
    }
    for connection in listener.incoming() {
        match connection {
            Ok(stream) => {
                let _ = handle(stream);
            }
            Err(error)
                if matches!(
                    error.kind(),
                    ErrorKind::Interrupted
                        | ErrorKind::ConnectionAborted
                        | ErrorKind::ConnectionReset
                ) =>
            {
                continue;
            }
            Err(error) => return Err(error),
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_explicit_container_mode_widens_the_listener() -> io::Result<()> {
        let parse = |args: &[&str]| bind_address(args.iter().map(OsString::from));
        assert_eq!(parse(&[])?, (Ipv4Addr::LOCALHOST, 18080));
        assert_eq!(parse(&["0"])?, (Ipv4Addr::LOCALHOST, 0));
        assert_eq!(parse(&["80", "--container"])?, (Ipv4Addr::UNSPECIFIED, 80));
        for args in [
            &["-1"][..],
            &["65536"],
            &["80", "other"],
            &["80", "--container", "extra"],
        ] {
            assert!(parse(args).is_err());
        }
        Ok(())
    }

    #[cfg(unix)]
    #[test]
    fn non_utf8_arguments_are_invalid_input() {
        use std::os::unix::ffi::OsStringExt;
        let invalid = OsString::from_vec(vec![0xff]);
        assert!(bind_address([invalid.clone()].into_iter()).is_err());
        assert!(bind_address(["80".into(), invalid].into_iter()).is_err());
    }
}
