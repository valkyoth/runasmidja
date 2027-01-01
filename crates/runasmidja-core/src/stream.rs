//! Single-stream accounting for the seed. No borrowed data crosses a call.
use crate::{Budget, Error, seed};

/// Whether the offered input includes the end of the stream.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum End {
    /// Another window may follow, even if this one is empty.
    More,
    /// No bytes follow the offered window.
    Eof,
}

/// What the host must do next.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Status {
    /// All current input was consumed. Supply the next window.
    NeedInput,
    /// Output filled. Retain any unread input and offer fresh capacity.
    NeedOutput,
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
        let stream = self.stream;
        if consumed > self.input || produced > self.output || (self.output == 0 && consumed != 0) {
            return Err(Error::InvalidProgress);
        }
        let valid = match status {
            Status::NeedInput => consumed == self.input && !stream.eof,
            Status::NeedOutput => produced == self.output,
            Status::Finished => consumed == self.input && stream.eof,
        };
        if !valid {
            return Err(Error::InvalidProgress);
        }
        // Admission proved both entire windows fit in the remaining totals.
        stream.counts.consumed += consumed;
        stream.counts.produced += produced;
        stream.unread = self.input - consumed;
        stream.closed = status == Status::Finished;
        Ok(stream.counts)
    }
}
