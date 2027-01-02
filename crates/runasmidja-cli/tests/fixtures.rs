//! Exercise the real stdin boundary and fixed diagnostics.
#![forbid(unsafe_code)]
use std::io::{self, Write};
use std::process::{Command, Output, Stdio};

fn invoke(data: &[u8]) -> io::Result<Output> {
    command(data, &[])
}

fn command(data: &[u8], args: &[&str]) -> io::Result<Output> {
    let mut child = Command::new(env!("CARGO_BIN_EXE_runasmidja-cli"))
        .args(args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()?;
    child
        .stdin
        .take()
        .ok_or(io::Error::other("missing stdin"))?
        .write_all(data)?;
    child.wait_with_output()
}

#[test]
fn bytes_empty_and_maximum() -> io::Result<()> {
    for (input, expected) in [
        (b"".as_slice(), b"".as_slice()),
        (b"48656c6c6f", b"Hello"),
        (b"00FF0a", b"\x00\xff\n"),
        (&[b'a'; 32768], &[0xaa; 16384]),
    ] {
        let actual = invoke(input)?;
        assert!(actual.status.success());
        assert_eq!(actual.stdout, expected);
        assert!(actual.stderr.is_empty());
    }
    Ok(())
}

#[test]
fn malformed_or_unbounded_never_echoes_input() -> io::Result<()> {
    for (input, diagnostic) in [
        (
            b"48656c6c6".as_slice(),
            "Unpaired final digit at byte 8 (zero-based).\n",
        ),
        (
            b"4Fnever echo secrets",
            "Expected a hexadecimal digit at byte 2 (zero-based).\n",
        ),
        (
            b"00\n",
            "Expected a hexadecimal digit at byte 2 (zero-based).\n",
        ),
        (&[b'f'; 32769], "Input exceeds 32768 bytes.\n"),
    ] {
        let actual = invoke(input)?;
        assert!(!actual.status.success());
        assert!(actual.stdout.is_empty());
        assert_eq!(actual.stderr, diagnostic.as_bytes());
    }
    let actual = Command::new(env!("CARGO_BIN_EXE_runasmidja-cli"))
        .arg("ignored")
        .output()?;
    assert!(!actual.status.success());
    assert!(actual.stdout.is_empty());
    assert_eq!(
        actual.stderr,
        b"Only --find is supported. Supply data on stdin.\n"
    );
    Ok(())
}

#[test]
fn offline_lookup_cannot_execute_input_or_expose_a_rejected_query() -> io::Result<()> {
    for term in ["HEX", "base16", "Bytes", "hex.de"] {
        let actual = command(term.as_bytes(), &["--find"])?;
        assert!(actual.status.success());
        assert_eq!(actual.stdout, b"hex.decode\t1\n");
        assert!(actual.stderr.is_empty());
    }
    for term in ["Encoder", "HEX.ENCODE"] {
        let actual = command(term.as_bytes(), &["--find"])?;
        assert!(actual.status.success());
        assert_eq!(actual.stdout, b"hex.encode\t1\n");
        assert!(actual.stderr.is_empty());
    }
    for term in ["48656c6c6f", "base64", ".*", &"ø".repeat(64)] {
        let actual = command(term.as_bytes(), &["--find"])?;
        assert!(actual.status.success());
        assert!(actual.stdout.is_empty() && actual.stderr.is_empty());
    }
    for term in [
        b"".as_slice(),
        b" ",
        b"\xff",
        b"secret\n",
        &[b'x'; 129],
        "ø".repeat(65).as_bytes(),
    ] {
        let actual = command(term, &["--find"])?;
        assert!(!actual.status.success());
        assert!(actual.stdout.is_empty());
        assert_eq!(
            actual.stderr,
            b"Use a nonblank search term of up to 128 UTF-8 bytes without controls.\n"
        );
    }
    let rejected = command(b"", &["--find", "secret"])?;
    assert!(!rejected.status.success());
    assert!(rejected.stdout.is_empty());
    assert_eq!(
        rejected.stderr,
        b"Only --find is supported. Supply data on stdin.\n"
    );
    Ok(())
}
