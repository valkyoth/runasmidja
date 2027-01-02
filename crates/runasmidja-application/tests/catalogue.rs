//! The installed subset is intentionally much smaller than the reference inventory.
#![forbid(unsafe_code)]

use runasmidja_application::{hex_recipe, search::find_local};
use runasmidja_ports::search::{Error, Query};

#[test]
fn lookup_is_literal_and_returns_the_first_installed_descriptor() -> Result<(), Error> {
    let descriptor = hex_recipe().map_err(|_| Error::Unavailable)?;
    for term in [
        "hex",
        "HEX.DECODE",
        "DeCoDer",
        "hexadecimal",
        "Base16",
        "bytes",
        "hex de",
    ] {
        assert_eq!(find_local(&Query::parse(term)?)?, Some(descriptor));
    }
    for term in ["encoder", "hex.encode", "Hex En"] {
        let recipe = find_local(&Query::parse(term)?)?.ok_or(Error::Unavailable)?;
        assert_eq!(recipe.operation.as_str(), "hex.encode");
        assert_eq!(recipe.revision.get(), 1);
    }
    for term in ["rot13", "hex*", ".*", " HEX ", "Base64", "48656c6c6f"] {
        assert_eq!(find_local(&Query::parse(term)?)?, None);
    }
    Ok(())
}
