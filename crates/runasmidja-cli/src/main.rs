//! Decode hexadecimal stdin or search installed descriptors without execution.
#![forbid(unsafe_code)]

use runasmidja::api::{Code, Problem};
use runasmidja::application::search::find_local;
use runasmidja::application::{EngineClient, LocalApproval, LocalEngine, hex_request};
use runasmidja::core::seed;
use runasmidja::engine::HEX_CAPACITY;
use runasmidja::ports::search::{Query, TEXT_BYTES};
use std::io::{self, Read, Write};
use std::process::ExitCode;
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

#[derive(Clone, Copy)]
enum Command {
    Decode,
    Find,
}

struct Bytes {
    data: [u8; HEX_CAPACITY],
    used: usize,
}

enum Failure {
    Query,
    Size,
    Input,
    Decode(Problem),
}

fn process(mut source: impl Read, command: Command) -> Result<Bytes, Failure> {
    let mut input = [0u8; seed::INPUT + 1];
    let capacity = match command {
        Command::Decode => seed::INPUT,
        Command::Find => TEXT_BYTES,
    };
    let input = input.get_mut(..=capacity).ok_or(Failure::Input)?;
    let mut used = 0;
    while let Some(room) = input.get_mut(used..) {
        if room.is_empty() {
            return Err(match command {
                Command::Decode => Failure::Size,
                Command::Find => Failure::Query,
            });
        }
        match source.read(room) {
            Ok(0) => break,
            Ok(n) if n <= room.len() => used += n,
            Err(error) if error.kind() == io::ErrorKind::Interrupted => continue,
            _ => return Err(Failure::Input),
        }
    }
    let mut data = [0u8; HEX_CAPACITY];
    let input = input.get(..used).ok_or(Failure::Size)?;
    if matches!(command, Command::Find) {
        let term = std::str::from_utf8(input).map_err(|_| Failure::Query)?;
        let query = Query::parse(term).map_err(|_| Failure::Query)?;
        let mut output = data.as_mut_slice();
        if let Some(recipe) = find_local(&query).map_err(|_| Failure::Input)? {
            writeln!(
                output,
                "{}\t{}",
                recipe.operation.as_str(),
                recipe.revision.get()
            )
            .map_err(|_| Failure::Input)?;
        }
        let used = HEX_CAPACITY
            .checked_sub(output.len())
            .ok_or(Failure::Input)?;
        return Ok(Bytes { data, used });
    }
    // Only the explicit decode command approves execution.
    let request = hex_request(1, 1).map_err(Failure::Decode)?;
    let approval = LocalApproval::approve(request, input);
    let receipt = LocalEngine
        .run(request, Some(approval), &mut data)
        .map_err(Failure::Decode)?;
    Ok(Bytes {
        data,
        used: receipt.counts.produced,
    })
}

fn run() -> Result<(), (&'static str, Option<u64>)> {
    let mut args = std::env::args_os().skip(1);
    let command = match (args.next(), args.next()) {
        (None, None) => Command::Decode,
        (Some(flag), None) if flag == "--find" => Command::Find,
        _ => return Err(("Only --find is supported. Supply data on stdin.", None)),
    };
    let (timeout, failed) = match command {
        Command::Decode => (
            "Decoder stopped or exceeded two seconds.",
            "Could not decode input.",
        ),
        Command::Find => (
            "Lookup stopped or exceeded two seconds.",
            "Could not search operations.",
        ),
    };
    let started = Instant::now();
    let limit = Duration::from_millis(u64::from(seed::DEADLINE_MS));
    let (sender, receiver) = mpsc::sync_channel(0);
    thread::Builder::new()
        .spawn(move || {
            let _ = sender.send(process(io::stdin().lock(), command));
        })
        .map_err(|_| (failed, None))?;
    let Ok(result) = receiver.recv_timeout(limit.saturating_sub(started.elapsed())) else {
        return Err((timeout, None));
    };
    if started.elapsed() >= limit {
        return Err((timeout, None));
    }
    let bytes = result.map_err(|error| match error {
        Failure::Query => (
            "Use a nonblank search term of up to 128 UTF-8 bytes without controls.",
            None,
        ),
        Failure::Size => ("Input exceeds 32768 bytes.", None),
        Failure::Decode(Problem {
            code: Code::InvalidDigit,
            offset: Some(offset),
        }) => ("Expected a hexadecimal digit", Some(offset.get())),
        Failure::Decode(Problem {
            code: Code::MissingDigit,
            offset: Some(offset),
        }) => ("Unpaired final digit", Some(offset.get())),
        _ => (failed, None),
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
