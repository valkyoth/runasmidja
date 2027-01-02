//! Run a local recipe, decode hexadecimal stdin or search installed descriptors.
#![forbid(unsafe_code)]

mod options;
use runasmidja::api::{Code, Problem};
use runasmidja::application::search::find_local;
use runasmidja::application::{EngineClient, LocalApproval, LocalEngine, hex_request};
use runasmidja::core::seed;
use runasmidja::ports::search::{Query, TEXT_BYTES};
use runasmidja_linear::{Approval, Sequence};
use std::io::{self, Read, Write};
use std::process::ExitCode;
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

#[derive(Clone, Copy)]
enum Command {
    Decode,
    Find,
    Recipe,
}

struct Bytes {
    data: Vec<u8>,
    used: usize,
}

enum Failure {
    Query,
    Size,
    Input,
    Decode(Problem),
    Recipe(runasmidja_linear::Failure),
}

// A channel message moves only the Vec handle. Large inline arrays can
// amplify stack use through Result and channel temporaries in debug builds.
fn buffer(size: usize) -> Result<Vec<u8>, Failure> {
    let mut bytes = Vec::new();
    bytes.try_reserve_exact(size).map_err(|_| Failure::Input)?;
    if bytes.capacity() != size {
        return Err(Failure::Input);
    }
    bytes.resize(size, 0);
    Ok(bytes)
}

fn process(mut source: impl Read, command: Command, steps: &Sequence) -> Result<Bytes, Failure> {
    let capacity = match command {
        Command::Decode | Command::Recipe => seed::INPUT,
        Command::Find => TEXT_BYTES,
    };
    let mut input = buffer(capacity.checked_add(1).ok_or(Failure::Input)?)?;
    let mut used = 0;
    while let Some(room) = input.get_mut(used..) {
        if room.is_empty() {
            return Err(match command {
                Command::Decode | Command::Recipe => Failure::Size,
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
    let available = match command {
        Command::Find => TEXT_BYTES,
        Command::Decode => runasmidja::engine::HEX_CAPACITY,
        Command::Recipe => seed::OUTPUT,
    };
    let mut data = buffer(available)?;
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
        let used = available.checked_sub(output.len()).ok_or(Failure::Input)?;
        return Ok(Bytes { data, used });
    }
    if matches!(command, Command::Recipe) {
        let grant = Approval::approve(steps.draft(), input);
        let receipt = runasmidja_linear::run(grant, &mut data).map_err(Failure::Recipe)?;
        return Ok(Bytes {
            data,
            used: receipt.counts.produced,
        });
    }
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

enum Location {
    Byte(u64),
    Recipe(runasmidja_linear::Failure),
}

fn run() -> Result<(), (&'static str, Option<Location>)> {
    let (command, steps) = options::parse().ok_or((
        "Use --find, --recipe with public steps or no flags. Supply data on stdin.",
        None,
    ))?;
    let (timeout, failed) = match command {
        Command::Decode => (
            "Decoder stopped or exceeded two seconds.",
            "Could not decode input.",
        ),
        Command::Recipe => (
            "Recipe stopped or exceeded two seconds.",
            "Could not run recipe.",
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
            let _ = sender.send(process(io::stdin().lock(), command, &steps));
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
        Failure::Recipe(error) => (error.code.token(), Some(Location::Recipe(error))),
        Failure::Size => ("Input exceeds 32768 bytes.", None),
        Failure::Decode(Problem {
            code: Code::InvalidDigit,
            offset: Some(offset),
        }) => (
            "Expected a hexadecimal digit",
            Some(Location::Byte(offset.get())),
        ),
        Failure::Decode(Problem {
            code: Code::MissingDigit,
            offset: Some(offset),
        }) => ("Unpaired final digit", Some(Location::Byte(offset.get()))),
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
            match position {
                Some(Location::Byte(at)) => {
                    let _ = writeln!(err, "{reason} at byte {at} (zero-based).");
                }
                Some(Location::Recipe(error)) => {
                    let _ = write!(err, "{reason}");
                    if let Some(i) = error.step {
                        let _ = write!(err, " step={i}");
                    }
                    if let Some(at) = error.offset {
                        let _ = write!(err, " byte={}", at.get());
                    }
                    let _ = writeln!(err);
                }
                None => {
                    let _ = writeln!(err, "{reason}");
                }
            }
            ExitCode::FAILURE
        }
    }
}
