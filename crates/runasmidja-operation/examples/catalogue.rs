//! Host-only export for scripts/build_catalogue.py. The checked fields
//! contain no tabs or newlines. Never accept user data on this channel.
#![forbid(unsafe_code)]
use runasmidja_operation::{CATALOGUE, Rule, verify};
use std::io::{self, Write};

fn main() -> io::Result<()> {
    verify(CATALOGUE).map_err(|_| io::ErrorKind::InvalidData)?;
    let mut out = io::stdout().lock();
    for row in CATALOGUE {
        let flags = row.requires;
        let errors = row
            .errors
            .iter()
            .map(|e| e.token())
            .collect::<Vec<_>>()
            .join(",");
        let mut fields = vec![
            row.id.to_owned(),
            row.revision.to_string(),
            row.title.to_owned(),
            row.help.to_owned(),
            format!("{:?}", row.input),
            format!("{:?}", row.output),
            row.input_limit.to_string(),
            row.output_limit.to_string(),
            format!("{:?}", row.shape),
            row.lossy.to_string(),
            flags.network.to_string(),
            flags.secrets.to_string(),
            flags.persistence.to_string(),
            flags.entropy.to_string(),
            row.sample.to_owned(),
            row.result.to_owned(),
            errors,
        ];
        if let Some(arg) = row.argument {
            fields.push(arg.name.to_owned());
            fields.push(arg.label.to_owned());
            match arg.rule {
                Rule::Choice { values, default } => {
                    fields.extend(["choice".to_owned(), values.join(","), default.to_owned()]);
                }
                Rule::Byte { example } => fields.extend(["byte".to_owned(), example.to_string()]),
                Rule::SecretRef => return Err(io::ErrorKind::PermissionDenied.into()),
            }
        } else {
            fields.push("none".to_owned());
        }
        writeln!(out, "{}", fields.join("\t"))?;
    }
    out.flush()
}
