//! Read a single bounded header under the connection's remaining time budget.
use std::io::{self, ErrorKind};
use std::time::Duration;

pub(super) fn read_request(
    buffer: &mut [u8],
    remaining: impl Fn() -> Duration,
    mut read: impl FnMut(&mut [u8], Duration) -> io::Result<usize>,
) -> io::Result<usize> {
    let mut used = 0;
    while used < buffer.len() {
        let budget = remaining();
        if budget.is_zero() {
            return Err(ErrorKind::TimedOut.into());
        }
        match read(&mut buffer[used..], budget) {
            Ok(0) => break,
            Ok(count) => used += count,
            Err(error) if error.kind() == ErrorKind::Interrupted => continue,
            Err(error) => return Err(error),
        }
        if buffer[..used].windows(4).any(|part| part == b"\r\n\r\n") {
            break;
        }
    }
    Ok(used)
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
}
