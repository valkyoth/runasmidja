//! Scalar WebAssembly boundary for a single dedicated worker.
//!
//! One fresh Wasm instance per request. Private state belongs to this thread.
//! No shared memory, raw pointers, allocator callbacks or imported functions.
#![forbid(unsafe_code)]

use runasmidja::core::seed;
use runasmidja::engine::{DecodeError, HEX_CAPACITY, decode_hex};
use std::cell::RefCell;

#[cfg(test)]
mod tests;

const REJECTED: u32 = u32::MAX;
const INVALID: u32 = 0x10000;
const MISSING: u32 = 0x20000;

struct Message {
    input: [u8; seed::INPUT],
    filled: usize,
    output: [u8; HEX_CAPACITY],
    produced: Option<usize>,
    closed: bool,
}

impl Message {
    const fn new() -> Self {
        Self {
            input: [0; seed::INPUT],
            filled: 0,
            output: [0; HEX_CAPACITY],
            produced: None,
            closed: false,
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

    fn finish(&mut self, length: u32) -> Option<u32> {
        if self.closed {
            return None;
        }
        self.closed = true;
        if self.filled != usize::try_from(length).ok()? {
            return None;
        }
        match decode_hex(self.input.get(..self.filled)?, &mut self.output) {
            Ok(counts) => {
                let size = u32::try_from(counts.produced).ok()?;
                self.produced = Some(counts.produced);
                Some(size)
            }
            Err(DecodeError::InvalidDigit(offset)) => {
                INVALID.checked_add(u32::try_from(offset.get()).ok()?)
            }
            Err(DecodeError::MissingDigit(offset)) => {
                MISSING.checked_add(u32::try_from(offset.get()).ok()?)
            }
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
pub extern "C" fn seed_finish(length: u32) -> u32 {
    MESSAGE
        .with(|state| state.try_borrow_mut().ok()?.finish(length))
        .unwrap_or(REJECTED)
}

/// Read only a published byte. Out-of-range and unpublished reads return u32::MAX.
pub extern "C" fn seed_read(index: u32) -> u32 {
    MESSAGE
        .with(|state| state.try_borrow().ok()?.read(index))
        .unwrap_or(REJECTED)
}
