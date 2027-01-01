//! Big-endian u16 length and bytes for a DER anchor, then the scoped token and EOF.
use super::{Failure, Grant, MAX_ANCHOR, MAX_TOKEN};
use openbao_sdk::{SecretString, sanitization::SecretBytes};
use std::io::Read;

fn length(input: &mut impl Read, maximum: usize) -> Result<usize, Failure> {
    let mut field = [0; 2];
    input
        .read_exact(&mut field)
        .map_err(|_| Failure::Configuration)?;
    let size = usize::from(u16::from_be_bytes(field));
    if (1..=maximum).contains(&size) {
        Ok(size)
    } else {
        Err(Failure::Configuration)
    }
}

impl Grant {
    /// Consume exactly one bounded handoff from the supervisor's private IPC stream.
    /// The supervisor must close its pipe and enforce a total subprocess deadline.
    pub fn read(mut input: impl Read) -> Result<Self, Failure> {
        let mut anchor = vec![0; length(&mut input, MAX_ANCHOR)?];
        input
            .read_exact(&mut anchor)
            .map_err(|_| Failure::Configuration)?;
        let size = length(&mut input, MAX_TOKEN)?;
        let mut scratch = SecretBytes::<MAX_TOKEN>::zeroed();
        scratch.try_transform(|storage| {
            let buffer = storage.get_mut(..size).ok_or(Failure::Configuration)?;
            input.read_exact(buffer).map_err(|_| Failure::Configuration)
        })?;
        if input.read(&mut [0]).map_err(|_| Failure::Configuration)? != 0 {
            return Err(Failure::Configuration);
        }
        let token = scratch.expose_secret(|storage| {
            let bytes = storage.get(..size).ok_or(Failure::Configuration)?;
            if !bytes.iter().all(u8::is_ascii_graphic) {
                return Err(Failure::Configuration);
            }
            let value = std::str::from_utf8(bytes).map_err(|_| Failure::Configuration)?;
            SecretString::try_from_str_bounded::<MAX_TOKEN>(value)
                .map_err(|_| Failure::Configuration)
        })?;
        Ok(Grant { anchor, token })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use openbao_sdk::ExposeSecret;

    fn frame(anchor: &[u8], token: &[u8]) -> Vec<u8> {
        let mut out = vec![];
        for value in [anchor, token] {
            out.extend(u16::try_from(value.len()).unwrap_or_default().to_be_bytes());
            out.extend(value);
        }
        out
    }

    #[test]
    fn exact_extremes() -> Result<(), Failure> {
        for (cert, token) in [(1, 1), (MAX_ANCHOR, MAX_TOKEN)] {
            let grant = Grant::read(frame(&vec![1; cert], &vec![b'a'; token]).as_slice())?;
            assert_eq!(grant.anchor.len(), cert);
            assert_eq!(grant.token.expose_secret().len(), token);
            assert!(!format!("{:?}", grant.token).contains("aaaa"));
        }
        Ok(())
    }

    #[test]
    fn no_partial_handoff_or_trailing_bytes() {
        let mut input = frame(b"anchor", b"fixture-canary");
        for end in 0..input.len() {
            assert!(Grant::read(&input[..end]).is_err());
        }
        input.push(0);
        assert!(Grant::read(input.as_slice()).is_err());
    }

    #[test]
    fn reject_empty_oversize_and_header_controls() {
        for input in [
            frame(&[], b"x"),
            frame(&[0; MAX_ANCHOR + 1], b"x"),
            frame(b"x", b""),
            frame(b"x", &[b'x'; MAX_TOKEN + 1]),
        ] {
            assert!(Grant::read(input.as_slice()).is_err());
        }
        for byte in u8::MIN..=u8::MAX {
            let input = frame(b"der", &[b't', byte]);
            assert_eq!(
                Grant::read(input.as_slice()).is_ok(),
                byte.is_ascii_graphic()
            );
        }
    }
}
