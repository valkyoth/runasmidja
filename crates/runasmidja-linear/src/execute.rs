use crate::Failure;
use runasmidja_api_model::Code;
use runasmidja_core::{Budget, Control, Counts, End, Error, Status, seed};
use runasmidja_kernel::{
    bytes::{Map, map_window, text},
    hex::{Incremental, encode_window},
};
use runasmidja_operation::Instruction;

pub(crate) fn step(
    op: Instruction,
    input: &[u8],
    output: &mut [u8],
    budget: &Budget,
    quantum: usize,
    mut proceed: impl FnMut(usize) -> bool,
) -> Result<(), Failure> {
    let mut decoder = if op == Instruction::DecodeHex {
        Some(Incremental::new(budget)?)
    } else {
        None
    };
    let window = match op {
        Instruction::EncodeHex(_) => quantum.min(seed::WINDOW / 2),
        _ => quantum,
    };
    let mut counts = Counts::default();
    loop {
        if !proceed(counts.consumed) {
            return Err(Code::Cancelled.into());
        }
        let unread = input.get(counts.consumed..).ok_or(Code::Failed)?;
        let capacity = output.get_mut(counts.produced..).ok_or(Code::Failed)?;
        let source = unread.get(..unread.len().min(window)).ok_or(Code::Failed)?;
        let size = capacity.len().min(seed::WINDOW);
        let dest = capacity.get_mut(..size).ok_or(Code::Failed)?;
        let end = if source.len() == unread.len() {
            End::Eof
        } else {
            End::More
        };
        let delta = match op {
            Instruction::DecodeHex => {
                let progress = decoder.as_mut().ok_or(Code::Failed)?.step(
                    source,
                    dest,
                    end,
                    Control::Run(window),
                )?;
                if !matches!(
                    (progress.status, end),
                    (Status::Finished, End::Eof) | (Status::NeedInput, End::More)
                ) {
                    return Err(Code::Failed.into());
                }
                progress.delta
            }
            Instruction::EncodeHex(case) => encode_window(source, dest, case, budget)?,
            Instruction::DecodeText | Instruction::EncodeText => {
                if op == Instruction::DecodeText && counts.consumed == 0 {
                    text(input, budget)?;
                }
                map_window(source, dest, Map::Copy, budget)?
            }
            Instruction::Xor(mask) => map_window(source, dest, Map::Xor(mask), budget)?,
        };
        if delta.consumed != source.len() || delta.produced > dest.len() {
            return Err(Code::Failed.into());
        }
        counts.consumed = counts
            .consumed
            .checked_add(delta.consumed)
            .ok_or(Error::Overflow)?;
        counts.produced = counts
            .produced
            .checked_add(delta.produced)
            .ok_or(Error::Overflow)?;
        if end == End::Eof {
            break;
        }
    }
    if counts.consumed != input.len() || counts.produced != output.len() {
        return Err(Code::Failed.into());
    }
    Ok(())
}
