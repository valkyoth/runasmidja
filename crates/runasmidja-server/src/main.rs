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
    serve(
        listener.incoming(),
        |stream| {
            let _ = handle(stream);
        },
        std::thread::sleep,
        io::stderr(),
    );
    Ok(())
}

// Keep the bound socket on transient network and descriptor failures.
// A persistent failure backs off as well, without spinning or logging a flood.
fn serve<T>(
    incoming: impl IntoIterator<Item = io::Result<T>>,
    mut handle: impl FnMut(T),
    mut wait: impl FnMut(Duration),
    mut diagnostics: impl Write,
) {
    let mut retrying = false;
    for connection in incoming {
        match connection {
            Ok(stream) => {
                retrying = false;
                handle(stream);
            }
            Err(error) => {
                if !retrying {
                    // Report only the error category. A closed stderr must not
                    // turn a recoverable listener error into a process failure.
                    let _ = writeln!(
                        diagnostics,
                        "Probe accept failed ({:?}), retrying",
                        error.kind()
                    );
                    retrying = true;
                }
                wait(Duration::from_millis(100));
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accept_faults_back_off_and_keep_the_same_listener() {
        let errors = [
            ErrorKind::Interrupted,
            ErrorKind::ConnectionAborted,
            ErrorKind::ConnectionReset,
            ErrorKind::NetworkDown,
            ErrorKind::Other,
        ];
        let incoming = errors
            .into_iter()
            .map(|kind| Err(io::Error::from(kind)))
            .chain([Ok(1), Err(io::Error::other("descriptor pressure")), Ok(2)]);
        let mut served = Vec::new();
        let mut waits = Vec::new();
        let mut diagnostics = Vec::new();
        serve(
            incoming,
            |stream| served.push(stream),
            |delay| waits.push(delay),
            &mut diagnostics,
        );
        assert_eq!(served, [1, 2]);
        assert_eq!(waits, [Duration::from_millis(100); 6]);
        assert_eq!(
            diagnostics,
            b"Probe accept failed (Interrupted), retrying\nProbe accept failed (Other), retrying\n"
        );
    }

    #[test]
    fn failed_logging_does_not_stop_retries() {
        let mut served = false;
        let mut waits = 0;
        serve(
            [Err(io::Error::other("private details")), Ok(())],
            |()| served = true,
            |_| waits += 1,
            &mut [][..],
        );
        assert!(served);
        assert_eq!(waits, 1);
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn linux_accept_faults_do_not_stop_the_probe() {
        for errno in [71, 24, 100] {
            // EPROTO, EMFILE, ENETDOWN on Linux x86_64.
            let mut served = false;
            let mut waits = 0;
            serve(
                [Err(io::Error::from_raw_os_error(errno)), Ok(())],
                |()| served = true,
                |_| waits += 1,
                io::sink(),
            );
            assert!(served);
            assert_eq!(waits, 1);
        }
    }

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
