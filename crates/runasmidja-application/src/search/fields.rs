use runasmidja_api_model::{
    Field, SCHEMA,
    Scalar::{Integer, Text},
};
use runasmidja_ports::search::{Cursor, Error, Request};

/// Validate the closed v1 metadata query. Transports must preserve duplicates
/// until this step. No authorization scope or provider-specific fields.
pub fn saved_request(fields: &[Field<'_>]) -> Result<Request, Error> {
    if !(3..=4).contains(&fields.len()) {
        return Err(Error::Malformed);
    }
    let (mut schema, mut query, mut limit, mut cursor) = (None, None, None, None);
    for &field in fields {
        match field {
            ("schema", Integer(n)) if schema.is_none() => schema = Some(n),
            ("query", Text(s)) if query.is_none() => query = Some(s),
            ("limit", Integer(n)) if limit.is_none() => limit = Some(n),
            ("cursor", Text(s)) if cursor.is_none() => cursor = Some(s),
            _ => return Err(Error::Malformed),
        }
    }
    let (Some(schema), Some(query), Some(limit)) = (schema, query, limit) else {
        return Err(Error::Malformed);
    };
    if schema != SCHEMA {
        return Err(Error::Schema);
    }
    Request::new(
        query,
        u64::from(limit),
        cursor.map(Cursor::parse).transpose()?,
    )
}
