//! Scalar WebAssembly boundary for a single dedicated worker.
//!
//! One fresh Wasm instance per request. Private state belongs to this thread.
//! No shared memory, raw pointers, allocator callbacks or imported functions.
#![forbid(unsafe_code)]

mod linear;
pub use linear::{linear_finish, linear_step};

use runasmidja::api::{Code, Problem};
use runasmidja::application::search::local_index;
use runasmidja::application::{EngineClient, LocalApproval, LocalEngine, hex_request};
use runasmidja::core::seed;
use runasmidja::ports::search::{Query, TEXT_BYTES};
use runasmidja_linear::Sequence;
use std::cell::RefCell;

#[cfg(test)]
mod tests;

const REJECTED: u32 = u32::MAX;
const INVALID: u32 = 0x10000;
const MISSING: u32 = 0x20000;
const INVALID_QUERY: u32 = 0x30000;

struct Message {
    input: [u8; seed::INPUT],
    filled: usize,
    output: [u8; seed::OUTPUT],
    produced: Option<usize>,
    closed: bool,
    sequence: Sequence,
}

impl Message {
    const fn new() -> Self {
        Self {
            input: [0; seed::INPUT],
            filled: 0,
            output: [0; seed::OUTPUT],
            produced: None,
            closed: false,
            sequence: Sequence::new(),
        }
    }

    fn push(&mut self, index: u32, byte: u32) -> Option<u32> {
        if self.closed {
            return None;
        }
        self.closed = true;
        if self.filled != usize::try_from(index).ok()? {
            return None;
        }
        *self.input.get_mut(self.filled)? = u8::try_from(byte).ok()?;
        self.filled += 1;
        self.closed = false;
        Some(0)
    }

    fn seal(&mut self, length: u32) -> Option<()> {
        if self.closed {
            return None;
        }
        self.closed = true;
        if self.filled != usize::try_from(length).ok()? {
            return None;
        }
        Some(())
    }

    fn find(&mut self, length: u32, run: u32, generation: u32) -> Option<u32> {
        self.seal(length)?;
        if !self.sequence.draft().is_empty() {
            return None;
        }
        if run == 0 || generation == 0 || self.filled > TEXT_BYTES {
            return None;
        }
        let query = core::str::from_utf8(self.input.get(..self.filled)?)
            .ok()
            .and_then(|s| Query::parse(s).ok());
        let Some(query) = query else {
            return Some(INVALID_QUERY);
        };
        match local_index(&query) {
            Some(index) => u32::try_from(index).ok()?.checked_add(1),
            None => Some(0),
        }
    }

    fn finish(&mut self, length: u32, run: u32, generation: u32) -> Option<u32> {
        self.seal(length)?;
        if !self.sequence.draft().is_empty() {
            return None;
        }
        let request = hex_request(run, generation).ok()?;
        let grant = LocalApproval::approve(request, self.input.get(..self.filled)?);
        match LocalEngine.run(request, Some(grant), &mut self.output) {
            Ok(receipt) => {
                let size = u32::try_from(receipt.counts.produced).ok()?;
                self.produced = Some(receipt.counts.produced);
                Some(size)
            }
            Err(Problem {
                code: Code::InvalidDigit,
                offset: Some(at),
            }) => INVALID.checked_add(u32::try_from(at.get()).ok()?),
            Err(Problem {
                code: Code::MissingDigit,
                offset: Some(at),
            }) => MISSING.checked_add(u32::try_from(at.get()).ok()?),
            Err(_) => None,
        }
    }

    fn read(&self, index: u32) -> Option<u32> {
        self.output
            .get(..self.produced?)?
            .get(usize::try_from(index).ok()?)
            .copied()
            .map(u32::from)
    }
}

thread_local! {
    static MESSAGE: RefCell<Message> = const { RefCell::new(Message::new()) };
}

/// Admit one byte at the exact next offset. Returns zero on success.
pub extern "C" fn seed_push(index: u32, byte: u32) -> u32 {
    MESSAGE
        .with(|state| state.try_borrow_mut().ok()?.push(index, byte))
        .unwrap_or(REJECTED)
}

/// Close input once. Return byte length, a classified error and offset, or u32::MAX.
pub extern "C" fn seed_finish(length: u32, run: u32, generation: u32) -> u32 {
    MESSAGE
        .with(|state| state.try_borrow_mut().ok()?.finish(length, run, generation))
        .unwrap_or(REJECTED)
}

/// Close without decoding. Return one-based slot, miss (0), invalid text (0x30000)
/// or a rejected frame (u32::MAX). Never publish input or result bytes.
pub extern "C" fn seed_find(length: u32, run: u32, generation: u32) -> u32 {
    MESSAGE
        .with(|state| state.try_borrow_mut().ok()?.find(length, run, generation))
        .unwrap_or(REJECTED)
}

/// Read only a published byte. Out-of-range and unpublished reads return u32::MAX.
pub extern "C" fn seed_read(index: u32) -> u32 {
    MESSAGE
        .with(|state| state.try_borrow().ok()?.read(index))
        .unwrap_or(REJECTED)
}
