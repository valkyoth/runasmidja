use crate::{ArtifactId, Code, Generation, Offset, OperationId, Revision, SCHEMA};

/// The only two control-plane types in the initial flat envelopes.
#[derive(Clone, Copy, Eq, PartialEq)]
pub enum Scalar<'a> {
    /// An exact unsigned integer with no fractional or exponential form.
    Integer(u32),
    /// Borrowed string, including a losslessly encoded u64 where specified.
    Text(&'a str),
}

/// Ordered input from a duplicate-preserving transport decoder.
pub type Field<'a> = (&'a str, Scalar<'a>);

fn get<'a>(fields: &[Field<'a>], key: &str) -> Result<Scalar<'a>, Code> {
    fields
        .iter()
        .find(|(k, _)| *k == key)
        .map(|(_, v)| *v)
        .ok_or(Code::Malformed)
}
fn number(fields: &[Field<'_>], key: &str) -> Result<u32, Code> {
    match get(fields, key)? {
        Scalar::Integer(n) => Ok(n),
        _ => Err(Code::Malformed),
    }
}
fn text<'a>(fields: &[Field<'a>], key: &str) -> Result<&'a str, Code> {
    match get(fields, key)? {
        Scalar::Text(s) => Ok(s),
        _ => Err(Code::Malformed),
    }
}

// Exact arity and a lookup of every distinct required name reject both
// unknown and repeated fields. Never collapse pairs into a map first.
fn check(fields: &[Field<'_>], arity: usize) -> Result<(), Code> {
    if fields.len() != arity || fields.iter().any(|(name, _)| name.len() > 16) {
        return Err(Code::Malformed);
    }
    if number(fields, "schema")? != SCHEMA {
        return Err(Code::Schema);
    }
    Ok(())
}

/// A validated single-step envelope. Parsing and editing do not run it.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Recipe<'a> {
    /// Requested operation. Installed support is checked separately.
    pub operation: OperationId<'a>,
    /// Exact operation semantics. No implicit upgrade or fallback.
    pub revision: Revision,
}

impl<'a> Recipe<'a> {
    /// Parse a v1 recipe with all fields required, in any order.
    pub fn from_fields(fields: &[Field<'a>]) -> Result<Self, Code> {
        check(fields, 3)?;
        Ok(Self {
            operation: OperationId::parse(text(fields, "operation")?)?,
            revision: Revision::new(number(fields, "revision")?)?,
        })
    }

    /// The canonical v1 fields. Input bytes and approvals have separate lifetimes.
    pub const fn fields(self) -> [Field<'a>; 3] {
        [
            ("schema", Scalar::Integer(SCHEMA)),
            ("operation", Scalar::Text(self.operation.as_str())),
            ("revision", Scalar::Integer(self.revision.get())),
        ]
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct Decimal<'a> {
    raw: &'a str,
    position: Offset,
}

impl<'a> Decimal<'a> {
    fn parse(raw: &'a str) -> Result<Self, Code> {
        if raw.is_empty()
            || raw.len() > 20
            || (raw.len() > 1 && raw.starts_with('0'))
            || !raw.bytes().all(|b| b.is_ascii_digit())
        {
            return Err(Code::Malformed);
        }
        let position = Offset::new(raw.parse::<u64>().map_err(|_| Code::Range)?);
        Ok(Self { raw, position })
    }
}

/// Checked start and exclusive end within one artifact generation.
/// A host must check ownership, availability and actual file length separately.
#[derive(Clone, Copy, Eq, PartialEq)]
pub struct ArtifactRef<'a> {
    id: ArtifactId<'a>,
    generation: Generation,
    start: Decimal<'a>,
    length: Decimal<'a>,
    end: Offset,
}

impl<'a> ArtifactRef<'a> {
    /// Reject numeric offsets, noncanonical decimals and overflowing ranges.
    pub fn from_fields(fields: &[Field<'a>]) -> Result<Self, Code> {
        check(fields, 5)?;
        let id = ArtifactId::parse(text(fields, "artifact")?)?;
        let generation =
            Generation::new(number(fields, "generation")?).map_err(|_| Code::Malformed)?;
        let start = Decimal::parse(text(fields, "offset")?)?;
        let length = Decimal::parse(text(fields, "length")?)?;
        let end = start
            .position
            .advance(length.position.get())
            .map_err(|_| Code::Range)?;
        Ok(Self {
            id,
            generation,
            start,
            length,
            end,
        })
    }

    /// Preserve canonical decimal strings across serialization, even above 2^53.
    pub const fn fields(self) -> [Field<'a>; 5] {
        [
            ("schema", Scalar::Integer(SCHEMA)),
            ("artifact", Scalar::Text(self.id.as_str())),
            ("generation", Scalar::Integer(self.generation.get())),
            ("offset", Scalar::Text(self.start.raw)),
            ("length", Scalar::Text(self.length.raw)),
        ]
    }

    /// Opaque identity.
    pub const fn id(self) -> ArtifactId<'a> {
        self.id
    }
    /// Expected artifact generation.
    pub const fn generation(self) -> Generation {
        self.generation
    }
    /// Inclusive absolute byte offset.
    pub const fn start(self) -> Offset {
        self.start.position
    }
    /// Requested byte length, possibly zero.
    pub const fn length(self) -> u64 {
        self.length.position.get()
    }
    /// Checked exclusive end.
    pub const fn end(self) -> Offset {
        self.end
    }
}

impl core::fmt::Debug for ArtifactRef<'_> {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        f.write_str("ArtifactRef(..)")
    }
}
