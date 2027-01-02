//! Single-stream accounting for the seed. No borrowed data crosses a call.
use crate::{Budget, Error, Ports, seed};

/// Whether the offered input includes the end of the stream.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum End {
    /// Another window may follow, even if this one is empty.
    More,
    /// No bytes follow the offered window.
    Eof,
}

/// Synchronous commands never wait for host resources.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Control {
    /// Allow a positive source-byte quantum up to the per-call window limit.
    Run(usize),
    /// Abandon all staged data, ignoring input and output buffers.
    Cancel,
}

/// What the host must do next.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Status {
    /// All current input was consumed. Supply the next window.
    NeedInput,
    /// Output filled. Retain any unread input and offer fresh capacity.
    NeedOutput,
    /// Yield to the host before resuming the exact unread suffix.
    Yield,
    /// EOF was consumed and all output was written.
    Finished,
}

/// Cumulative counts validated against every input and output window.
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub struct Counts {
    /// Source bytes consumed.
    pub consumed: usize,
    /// Result bytes produced.
    pub produced: usize,
}

/// Exact per-call progress and validated cumulative totals.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
#[must_use]
pub struct Progress {
    /// Only this call's accepted prefixes.
    pub delta: Counts,
    /// All successful calls in this stream.
    pub total: Counts,
    /// Only Finished is terminal success.
    pub status: Status,
}

/// One stream with fixed seed limits, borrowing the run's shared budget.
#[derive(Debug)]
pub struct Stream<'a> {
    budget: &'a Budget,
    counts: Counts,
    unread: usize,
    eof: bool,
    closed: bool,
}

impl<'a> Stream<'a> {
    /// Begin an empty stream. No EOF is inferred from size.
    pub const fn new(budget: &'a Budget) -> Self {
        Self {
            budget,
            counts: Counts {
                consumed: 0,
                produced: 0,
            },
            unread: 0,
            eof: false,
            closed: false,
        }
    }

    /// Cumulative accepted progress. A terminal error does not publish these bytes.
    pub const fn counts(&self) -> Counts {
        self.counts
    }

    /// Admit a call before giving it the supplied slices. Charge at least one
    /// unit for the attempt, including zero-progress retries. Callers must also
    /// charge operation-specific work before doing it.
    ///
    /// An admission error, lost guard or invalid completion closes this stream.
    /// The caller retains the exact unread suffix. This boundary checks its
    /// length and EOF, but cannot check byte identity without owning the data.
    pub fn begin(
        &mut self,
        input: usize,
        output: usize,
        end: End,
    ) -> Result<Window<'_, 'a>, Error> {
        if self.closed {
            return Err(Error::Closed);
        }
        self.closed = true;
        self.budget.spend(1)?;
        if input > seed::WINDOW || output > seed::WINDOW {
            return Err(Error::WindowLimit);
        }
        if input > seed::INPUT - self.counts.consumed {
            return Err(Error::InputLimit);
        }
        if output > seed::OUTPUT - self.counts.produced {
            return Err(Error::OutputLimit);
        }
        if input < self.unread || (self.eof && (input != self.unread || end != End::Eof)) {
            return Err(Error::InvalidProgress);
        }
        self.eof = end == End::Eof;
        Ok(Window {
            stream: self,
            input,
            output,
        })
    }
}

/// A one-use admission. Dropping it without a valid completion fails closed.
#[must_use]
#[derive(Debug)]
pub struct Window<'s, 'a> {
    stream: &'s mut Stream<'a>,
    input: usize,
    output: usize,
}

impl Window<'_, '_> {
    /// Accept only a progress report consistent with the admitted window.
    /// Returns new totals. Only `Finished` permits terminal publication.
    /// A window with no output capacity never consumes seed input.
    pub fn commit(self, consumed: usize, produced: usize, status: Status) -> Result<Counts, Error> {
        Ok(self.report(consumed, produced, status)?.total)
    }

    /// Consume the one-use admission, checking the port report and returning
    /// both per-window counts and cumulative accepted counts.
    pub fn report(
        self,
        consumed: usize,
        produced: usize,
        status: Status,
    ) -> Result<Progress, Error> {
        let stream = self.stream;
        let end = if stream.eof { End::Eof } else { End::More };
        Ports::check(
            [(self.input, end)],
            [self.output],
            [consumed],
            [produced],
            status,
        )?;
        stream.counts = Counts {
            consumed: stream
                .counts
                .consumed
                .checked_add(consumed)
                .ok_or(Error::Overflow)?,
            produced: stream
                .counts
                .produced
                .checked_add(produced)
                .ok_or(Error::Overflow)?,
        };
        stream.unread = self.input - consumed;
        stream.closed = status == Status::Finished;
        Ok(Progress {
            delta: Counts { consumed, produced },
            total: stream.counts,
            status,
        })
    }
}
