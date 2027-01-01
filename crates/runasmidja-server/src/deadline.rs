//! Read and respond under one connection budget, including partial I/O.
use std::io::{self, ErrorKind};
use std::time::Duration;

pub(super) fn read_request(
    buffer: &mut [u8],
    remaining: impl Fn() -> Duration,
    mut read: impl FnMut(&mut [u8], Duration) -> io::Result<usize>,
) -> io::Result<usize> {
    let mut used: usize = 0;
    while used < buffer.len() {
        let budget = remaining();
        if budget.is_zero() {
            return Err(ErrorKind::TimedOut.into());
        }
        let scan_from = used.saturating_sub(3);
        match read(&mut buffer[used..], budget) {
            Ok(0) => break,
            Ok(count) if count <= buffer.len() - used => used += count,
            Ok(_) => return Err(ErrorKind::InvalidData.into()),
            Err(error) if error.kind() == ErrorKind::Interrupted => continue,
            Err(error) => return Err(error),
        }
        if buffer[scan_from..used]
            .windows(4)
            .any(|part| part == b"\r\n\r\n")
        {
            break;
        }
    }
    Ok(used)
}

pub(super) fn write_response(
    mut response: &[u8],
    remaining: impl Fn() -> Duration,
    mut write: impl FnMut(&[u8], Duration) -> io::Result<usize>,
) -> io::Result<()> {
    while !response.is_empty() {
        let budget = remaining();
        if budget.is_zero() {
            return Err(ErrorKind::TimedOut.into());
        }
        match write(response, budget) {
            Ok(0) => return Err(ErrorKind::WriteZero.into()),
            Ok(count) => response = response.get(count..).ok_or(ErrorKind::InvalidData)?,
            Err(error) if error.kind() == ErrorKind::Interrupted => continue,
            Err(error) => return Err(error),
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::Cell;

    #[test]
    fn progress_and_interruptions_share_one_budget() {
        let ticks = Cell::new(3);
        let mut budgets = Vec::new();
        let result = read_request(
            &mut [0; 32],
            || Duration::from_millis(ticks.get()),
            |out, budget| {
                budgets.push(budget.as_millis());
                ticks.set(ticks.get() - 1);
                if ticks.get() == 1 {
                    return Err(ErrorKind::Interrupted.into());
                }
                out[0] = b'x';
                Ok(1)
            },
        );
        assert_eq!(budgets, [3, 2, 1]);
        assert_eq!(
            result.err().map(|error| error.kind()),
            Some(ErrorKind::TimedOut)
        );
    }

    #[test]
    fn timely_fragments_complete() -> io::Result<()> {
        let mut fragments = [b"GET /healthz HTTP/1.1\r\n".as_slice(), b"\r\n"].into_iter();
        let mut buffer = [0; 64];
        let used = read_request(
            &mut buffer,
            || Duration::from_secs(1),
            |out, _| {
                let fragment = fragments.next().ok_or(ErrorKind::UnexpectedEof)?;
                out[..fragment.len()].copy_from_slice(fragment);
                Ok(fragment.len())
            },
        )?;
        assert_eq!(&buffer[..used], b"GET /healthz HTTP/1.1\r\n\r\n");
        Ok(())
    }

    #[test]
    fn finds_terminator_at_every_fragment_boundary() -> io::Result<()> {
        let input = b"GET /healthz HTTP/1.1\r\nHost: a\r\n\r\n";
        for size in 1..=input.len() {
            let mut chunks = input.chunks(size);
            let mut buffer = [0; 128];
            let used = read_request(
                &mut buffer,
                || Duration::from_secs(1),
                |out, _| {
                    let part = chunks.next().ok_or(ErrorKind::UnexpectedEof)?;
                    out[..part.len()].copy_from_slice(part);
                    Ok(part.len())
                },
            )?;
            assert_eq!(&buffer[..used], input);
        }
        Ok(())
    }

    #[test]
    fn interrupted_and_partial_writes_cannot_renew_the_deadline() {
        let ticks = Cell::new(2);
        let mut bytes = Vec::new();
        let result = write_response(
            b"ok",
            || Duration::from_millis(ticks.get()),
            |part, budget| {
                ticks.set(ticks.get() - 1);
                if budget.as_millis() == 2 {
                    return Err(ErrorKind::Interrupted.into());
                }
                bytes.push(part[0]);
                Ok(1)
            },
        );
        assert_eq!(bytes, b"o");
        assert_eq!(result.err().map(|e| e.kind()), Some(ErrorKind::TimedOut));
    }

    #[test]
    fn short_writes_and_broken_io_are_handled() -> io::Result<()> {
        let budget = || Duration::from_secs(1);
        let mut out = Vec::new();
        write_response(b"ok", budget, |data, _| {
            out.push(data[0]);
            Ok(1)
        })?;
        assert_eq!(out, b"ok");
        for count in [0, usize::MAX] {
            assert!(write_response(b"ok", budget, |_, _| Ok(count)).is_err());
        }
        assert!(read_request(&mut [0; 4], budget, |_, _| Ok(usize::MAX)).is_err());
        Ok(())
    }
}
