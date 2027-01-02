use super::{DecodeError, High, decode_prefix};
use runasmidja_core::{Budget, Control, End, Error, Progress, Reservation, Status, Stream, seed};

struct Live<'a> {
    stream: Stream<'a>,
    high: Option<High>,
    _state: Reservation<'a>,
}

/// Streaming hex with one pending high nibble. No input or destination borrow
/// survives a call. A host must retain the exact unread suffix and discard
/// staging on failure or cancellation.
pub struct Incremental<'a> {
    budget: &'a Budget,
    live: Option<Live<'a>>,
}

impl<'a> Incremental<'a> {
    /// Claim state, including the carry slot, before starting the stream.
    /// The caller reserves its own source and destination backing stores.
    pub fn new(budget: &'a Budget) -> Result<Self, Error> {
        let state = budget.reserve(size_of::<Self>())?;
        Ok(Self {
            budget,
            live: Some(Live {
                stream: Stream::new(budget),
                high: None,
                _state: state,
            }),
        })
    }

    /// Consume at most the requested quantum. Exhausted output takes
    /// precedence over yielding. EOF is sticky even when only part of the
    /// final slice could be consumed. Completion, error and cancellation
    /// release the live reservation and close this instance.
    pub fn step(
        &mut self,
        input: &[u8],
        staged: &mut [u8],
        end: End,
        control: Control,
    ) -> Result<Progress, DecodeError> {
        let mut live = self.live.take().ok_or(Error::Closed)?;
        let Control::Run(quantum) = control else {
            return Err(Error::Cancelled.into());
        };
        let start = live.stream.counts().consumed;
        let window = live.stream.begin(input.len(), staged.len(), end)?;
        if !(1..=seed::WINDOW).contains(&quantum) {
            return Err(Error::WindowLimit.into());
        }
        // Never start a pair that the current output credit cannot finish.
        let credit = staged
            .len()
            .checked_mul(2)
            .ok_or(Error::Overflow)?
            .saturating_sub(usize::from(live.high.is_some()));
        let read = input.len().min(credit).min(quantum);
        let source = input.get(..read).ok_or(Error::InvalidProgress)?;
        let wrote = decode_prefix(self.budget, &mut live.high, start, source, staged)?;
        let status = if read < input.len() {
            if wrote == staged.len() {
                Status::NeedOutput
            } else {
                Status::Yield
            }
        } else if end == End::More {
            Status::NeedInput
        } else if let Some(high) = live.high {
            return Err(DecodeError::MissingDigit(high.at));
        } else {
            Status::Finished
        };
        let progress = window.report(read, wrote, status)?;
        if status != Status::Finished {
            self.live = Some(live);
        }
        Ok(progress)
    }
}
