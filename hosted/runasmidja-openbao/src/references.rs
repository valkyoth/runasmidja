//! The private fixture admits exactly one workspace and three versioned uses.
use super::Grant;
use openbao_sdk::{
    ExposeSecret,
    sanitization::SecretBytes,
    secrets::kv2::{Kv2Secret, Kv2ServiceConfig},
};
use runasmidja_ports::secrets::{
    Lease, Material, Purpose, Receipt, Refused, SecretRef, SecretStore,
};
use std::num::NonZeroU16;
use std::time::{Duration, Instant};

const PRIVATE_WORKSPACE: u32 = 1;
const FIXTURE_VERSION: u32 = 1;

/// A trusted supervisor hands off a scoped token and a narrower authorized purpose.
/// This fixture maps no request-supplied path, tenant name or arbitrary field.
pub struct FixtureStore {
    grant: Grant,
    port: NonZeroU16,
    lease: Lease,
    started: Instant,
    budget: Duration,
    rotating: bool,
}

impl FixtureStore {
    /// Start a single bounded handoff using the supervisor's remaining grant window.
    /// Authority must come from the supervisor, never from the requesting client.
    pub fn authorized(
        grant: Grant,
        port: NonZeroU16,
        approved: Purpose,
        remaining_ms: u32,
    ) -> Result<Self, Refused> {
        let binding = SecretRef::new(PRIVATE_WORKSPACE, approved, FIXTURE_VERSION)?;
        Ok(Self {
            grant,
            port,
            lease: Lease::new(binding, remaining_ms)?,
            started: Instant::now(),
            budget: Duration::from_millis(u64::from(remaining_ms)),
            rotating: false,
        })
    }

    /// Use the separately provisioned two-slot registry test profile.
    /// The caller supplies its trusted active epoch under the fixture lock.
    pub fn rotating_registry(
        grant: Grant,
        port: NonZeroU16,
        epoch: u32,
        remaining_ms: u32,
    ) -> Result<Self, Refused> {
        if !matches!(epoch, 1 | 2) {
            return Err(Refused);
        }
        let binding = SecretRef::new(PRIVATE_WORKSPACE, Purpose::RegistryRead, epoch)?;
        let mut store = Self::authorized(grant, port, Purpose::RegistryRead, remaining_ms)?;
        store.lease = Lease::new(binding, remaining_ms)?;
        store.rotating = true;
        Ok(store)
    }

    async fn acquire(
        self,
        request: SecretRef,
    ) -> Result<(Lease, Kv2Secret<Kv2ServiceConfig>), Refused> {
        let client = self.grant.connect(self.port).await.map_err(|_| Refused)?;
        self.lease.check(request, elapsed(self.started)?)?;
        if self.rotating {
            let record = super::rotation::read_current(&client, request).await?;
            return Ok((self.lease, record));
        }
        let path = match request.purpose() {
            Purpose::PostgresScramSha256 | Purpose::ValkeyAcl => "runtime",
            Purpose::RegistryRead => "work-registry",
        };
        let record = client
            .kv2("runasmidja")
            .map_err(|_| Refused)?
            .read_version(path, u64::from(request.version()))
            .await
            .map_err(|_| Refused)?;
        Ok((self.lease, record))
    }
}

fn elapsed(started: Instant) -> Result<u64, Refused> {
    u64::try_from(started.elapsed().as_millis()).map_err(|_| Refused)
}

fn field<'a>(data: &'a Kv2ServiceConfig, name: &str) -> Result<&'a [u8], Refused> {
    let value = data.get(name).ok_or(Refused)?.expose_secret().as_bytes();
    if value.len() != 64 || !value.iter().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) {
        return Err(Refused);
    }
    Ok(value)
}

fn select(record: &Kv2Secret<Kv2ServiceConfig>, request: SecretRef) -> Result<&[u8], Refused> {
    let meta = &record.metadata;
    if meta.version != u64::from(request.version())
        || meta.created_time.is_empty()
        || meta.destroyed
        || !meta.deletion_time.is_empty()
    {
        return Err(Refused);
    }
    let data = &record.data;
    match request.purpose() {
        Purpose::RegistryRead if data.len() == 1 => field(data, "credential"),
        purpose @ (Purpose::PostgresScramSha256 | Purpose::ValkeyAcl) if data.len() == 2 => {
            let database = field(data, "database_password")?;
            let cache = field(data, "valkey_password")?;
            let mut first = SecretBytes::<64>::zeroed();
            first.copy_from_slice(database).map_err(|_| Refused)?;
            if first.constant_time_eq(cache) {
                return Err(Refused);
            }
            Ok(if purpose == Purpose::PostgresScramSha256 {
                database
            } else {
                cache
            })
        }
        _ => Err(Refused),
    }
}

impl SecretStore for FixtureStore {
    async fn deliver(
        self,
        request: SecretRef,
        consumer: impl FnOnce(Material<'_>) -> Result<(), Refused>,
    ) -> Result<Receipt, Refused> {
        self.lease.check(request, elapsed(self.started)?)?;
        let remaining = self
            .budget
            .checked_sub(self.started.elapsed())
            .ok_or(Refused)?;
        let started = self.started;
        // The rotating fixture stores each logical key in its own immutable
        // physical KV slot at revision one. It separately verifies policy.
        let physical = if self.rotating {
            SecretRef::new(PRIVATE_WORKSPACE, Purpose::RegistryRead, 1)?
        } else {
            request
        };
        let (lease, record) = tokio::time::timeout(remaining, self.acquire(request))
            .await
            .map_err(|_| Refused)??;
        let bytes = select(&record, physical)?;
        lease.deliver(request, elapsed(started)?, bytes, consumer)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use openbao_sdk::serde_json::{self, json};

    fn request(kind: Purpose) -> Result<SecretRef, Refused> {
        SecretRef::new(1, kind, 1)
    }

    #[test]
    fn exact_field_and_record_validation() -> Result<(), Refused> {
        let db = request(Purpose::PostgresScramSha256)?;
        let cache = request(Purpose::ValkeyAcl)?;
        let build = request(Purpose::RegistryRead)?;
        let mut original = json!({
            "metadata": {"created_time":"test", "version":1,"deletion_time":"","destroyed":false},
            "data":{"database_password":"0".repeat(64), "valkey_password":"a".repeat(64)}
        });
        let decode =
            |doc| serde_json::from_value::<Kv2Secret<Kv2ServiceConfig>>(doc).map_err(|_| Refused);
        let valid = decode(original.clone())?;
        assert!(select(&valid, db)? == [b'0'; 64]);
        assert!(select(&valid, cache)? == [b'a'; 64]);
        assert!(select(&valid, build).is_err());
        for (key, value) in [
            ("version", json!(2)),
            ("destroyed", json!(true)),
            ("deletion_time", json!("deleted")),
            ("created_time", json!("")),
        ] {
            let mut bad = original.clone();
            bad["metadata"][key] = value;
            assert!(select(&decode(bad)?, db).is_err());
        }
        for bad in [
            "0".repeat(64),
            "F".repeat(64),
            "x".repeat(64),
            "b".repeat(63),
            "b".repeat(65),
        ] {
            let mut malformed = original.clone();
            malformed["data"]["valkey_password"] = json!(bad);
            assert!(select(&decode(malformed)?, db).is_err());
        }
        original["data"] = json!({"credential":"f".repeat(64)});
        assert!(select(&decode(original.clone())?, build)? == [b'f'; 64]);
        assert!(select(&decode(original.clone())?, cache).is_err());
        original["data"]["extra"] = json!("x");
        assert!(select(&decode(original)?, build).is_err());
        Ok(())
    }

    #[test]
    fn duplicate_fields_are_refused() {
        let duplicate = r#"{"credential":"first","credential":"other"}"#;
        assert!(serde_json::from_str::<Kv2ServiceConfig>(duplicate).is_err());
    }
}
