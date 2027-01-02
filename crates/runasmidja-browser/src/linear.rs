use super::{Code, MESSAGE, Message, REJECTED};
use runasmidja_linear::{Approval, Failure, run};

/// Add one build-local descriptor slot in sequence. See Sequence::push.
/// An invalid slot, order, version or argument permanently rejects the frame.
pub extern "C" fn linear_step(index: u32, slot: u32, revision: u32, argument: u32) -> u32 {
    MESSAGE
        .with(|state| {
            state
                .try_borrow_mut()
                .ok()?
                .step(index, slot, revision, argument)
        })
        .unwrap_or(REJECTED)
}

/// Execute a fully assembled local request. Returns 0–65,536 on success.
/// Errors encode a category, step and byte position. No partial data is readable.
pub extern "C" fn linear_finish(length: u32, run_id: u32, generation: u32, steps: u32) -> u32 {
    MESSAGE
        .with(|state| {
            state
                .try_borrow_mut()
                .ok()?
                .linear(length, run_id, generation, steps)
        })
        .unwrap_or(REJECTED)
}

impl Message {
    fn step(&mut self, index: u32, slot: u32, revision: u32, argument: u32) -> Option<u32> {
        if self.closed {
            return None;
        }
        self.closed = true;
        if self.filled != 0 {
            return None;
        }
        self.sequence
            .push(
                usize::try_from(index).ok()?,
                usize::try_from(slot).ok()?,
                revision,
                argument,
            )
            .ok()?;
        self.closed = false;
        Some(0)
    }

    fn linear(&mut self, length: u32, run_id: u32, generation: u32, steps: u32) -> Option<u32> {
        self.seal(length)?;
        let draft = self.sequence.draft();
        if run_id == 0
            || generation == 0
            || draft.is_empty()
            || draft.len() != usize::try_from(steps).ok()?
        {
            return None;
        }
        let grant = Approval::approve(draft, self.input.get(..self.filled)?);
        match run(grant, &mut self.output) {
            Ok(receipt) => {
                let size = u32::try_from(receipt.counts.produced).ok()?;
                self.produced = Some(receipt.counts.produced);
                Some(size)
            }
            Err(error) => encode(error),
        }
    }
}

// One byte of code and one of step, then two bytes of offset. Positions
// are one-based in this private ABI. Zero means no position.
fn encode(error: Failure) -> Option<u32> {
    let code = match error.code {
        Code::InvalidDigit => 1,
        Code::InvalidUtf8 => 2,
        Code::Type => 3,
        Code::Range => 4,
        Code::Limit => 5,
        _ => return None,
    };
    let step = match error.step {
        Some(i) => u8::try_from(i).ok()?.checked_add(1)?,
        None => 0,
    };
    let at = match error.offset {
        Some(n) => u16::try_from(n.get()).ok()?.checked_add(1)?,
        None => 0,
    };
    let [a, b] = at.to_be_bytes();
    Some(u32::from_be_bytes([code, step, a, b]))
}

#[cfg(test)]
mod tests {
    use super::*;
    use runasmidja::operation::CATALOGUE;
    fn slot(name: &str) -> u32 {
        CATALOGUE
            .iter()
            .position(|row| row.id == name)
            .and_then(|i| u32::try_from(i).ok())
            .unwrap_or(REJECTED)
    }

    #[test]
    fn step_order_and_profile_cannot_change() {
        for fields in [
            (0, 0, 2, 0),
            (0, 0, 1, 1),
            (1, 0, 1, 0),
            (0, REJECTED, 1, 0),
            (0, slot("bytes.xor"), 1, 257),
        ] {
            let mut msg = Message::new();
            assert_eq!(msg.step(fields.0, fields.1, fields.2, fields.3), None);
            assert_eq!(msg.step(0, 0, 1, 0), None);
            assert_eq!(msg.push(0, 1), None);
            assert_eq!(msg.linear(0, 1, 1, 1), None);
            assert_eq!(msg.read(0), None);
        }
        for mode in 0..=6 {
            let mut msg = Message::new();
            assert_eq!(msg.step(0, 0, 1, 0), Some(0));
            assert_eq!(msg.push(0, 65), Some(0));
            let value = match mode {
                0 => msg.finish(1, 1, 1),
                1 => msg.find(1, 1, 1),
                2 => msg.step(1, 1, 1, 0),
                3 => msg.linear(0, 1, 1, 1),
                4 => msg.linear(1, 0, 1, 1),
                5 => msg.linear(1, 1, 0, 1),
                _ => msg.linear(1, 1, 1, 2),
            };
            assert_eq!(value, None);
            assert_eq!(msg.linear(1, 1, 1, 1), None);
            assert_eq!(msg.read(0), None);
        }
    }

    #[test]
    fn step_diagnostic_and_atomic_publication() {
        for valid in [false, true] {
            let mut msg = Message::new();
            for (i, key) in ["hex.decode", "text.decode"].iter().enumerate() {
                assert_eq!(msg.step(i as u32, slot(key), 1, 0), Some(0));
            }
            let input = if valid { b"4142" } else { b"41ff" };
            for (i, b) in input.iter().enumerate() {
                assert_eq!(msg.push(i as u32, u32::from(*b)), Some(0));
            }
            assert_eq!(msg.read(0), None);
            if valid {
                assert_eq!(msg.linear(4, 1, 1, 2), Some(2));
                assert_eq!(msg.read(1), Some(66));
            } else {
                assert_eq!(msg.linear(4, 1, 1, 2), Some(0x02020002));
                assert_eq!(msg.read(0), None);
            }
            assert_eq!(msg.linear(4, 1, 1, 2), None);
        }
    }
}
