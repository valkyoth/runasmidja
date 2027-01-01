//! Decode strict hexadecimal stdin, writing only a complete result to stdout.
#![forbid(unsafe_code)]

use runasmidja::api::{Code, Problem};
use runasmidja::application::{EngineClient, LocalApproval, LocalEngine, hex_request};
use runasmidja::core::seed;
use runasmidja::engine::HEX_CAPACITY;
use std::io::{self, Read, Write};
use std::process::ExitCode;
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

struct Bytes {
    data: [u8; HEX_CAPACITY],
    used: usize,
}

enum Failure {
    Size,
    Input,
    Decode(Problem),
}

fn decode(mut source: impl Read) -> Result<Bytes, Failure> {
    let mut input = [0u8; seed::INPUT + 1];
    let mut used = 0;
    while let Some(room) = input.get_mut(used..) {
        if room.is_empty() {
            return Err(Failure::Size);
        }
        match source.read(room) {
            Ok(0) => break,
            Ok(n) if n <= room.len() => used += n,
            Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
            _ => return Err(Failure::Input),
        }
    }
    let mut data = [0u8; HEX_CAPACITY];
    // Each explicit CLI invocation owns one local session and one request.
    let request = hex_request(1, 1).map_err(Failure::Decode)?;
    let approval = LocalApproval::approve(request, input.get(..used).ok_or(Failure::Size)?);
    let receipt = LocalEngine
        .run(request, Some(approval), &mut data)
        .map_err(Failure::Decode)?;
    Ok(Bytes {
        data,
        used: receipt.counts.produced,
    })
}

fn run() -> Result<(), (&'static str, Option<u64>)> {
    if std::env::args_os().len() != 1 {
        return Err(("Use stdin only, without arguments.", None));
    }
    let started = Instant::now();
    let limit = Duration::from_millis(u64::from(seed::DEADLINE_MS));
    let (sender, receiver) = mpsc::sync_channel(0);
    thread::Builder::new()
        .spawn(move || {
            let _ = sender.send(decode(io::stdin().lock()));
        })
        .map_err(|_| ("Could not start decoder.", None))?;
    let Ok(result) = receiver.recv_timeout(limit.saturating_sub(started.elapsed())) else {
        return Err(("Decoder stopped or exceeded two seconds.", None));
    };
    if started.elapsed() >= limit {
        return Err(("Decoder exceeded two seconds.", None));
    }
    let bytes = result.map_err(|error| match error {
        Failure::Size => ("Input exceeds 32768 bytes.", None),
        Failure::Decode(Problem {
            code: Code::InvalidDigit,
            offset: Some(offset),
        }) => ("Expected a hexadecimal digit", Some(offset.get())),
        Failure::Decode(Problem {
            code: Code::MissingDigit,
            offset: Some(offset),
        }) => ("Unpaired final digit", Some(offset.get())),
        _ => ("Could not decode input.", None),
    })?;
    let output = bytes
        .data
        .get(..bytes.used)
        .ok_or(("Invalid output length.", None))?;
    let mut sink = io::stdout().lock();
    sink.write_all(output)
        .and_then(|()| sink.flush())
        .map_err(|_| ("Could not write result.", None))
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err((reason, position)) => {
            let mut err = io::stderr().lock();
            if let Some(position) = position {
                let _ = writeln!(err, "{reason} at byte {position} (zero-based).");
            } else {
                let _ = writeln!(err, "{reason}");
            }
            ExitCode::FAILURE
        }
    }
}
