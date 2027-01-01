//! The fixture serializes publication with the supervisor lock. The second
//! read detects a change during resolution. It is not a distributed transaction.
use openbao_sdk::{
    Authenticated, Client, ExposeSecret,
    secrets::kv2::{Kv2, Kv2Secret, Kv2ServiceConfig},
};
use runasmidja_ports::secrets::{KeyPolicy, Purpose, Refused, SecretRef};

async fn check_epoch(kv: &Kv2<'_>, request: SecretRef) -> Result<(), Refused> {
    let policy = kv
        .read::<Kv2ServiceConfig>("rotation/active")
        .await
        .map_err(|_| Refused)?;
    let meta = policy.metadata;
    if meta.created_time.is_empty()
        || meta.destroyed
        || !meta.deletion_time.is_empty()
        || policy.data.len() != 1
    {
        return Err(Refused);
    }
    let epoch = match (
        policy.data.get("epoch").ok_or(Refused)?.expose_secret(),
        meta.version,
    ) {
        ("1", 1) => 1,
        ("2", 2) => 2,
        _ => return Err(Refused),
    };
    let active = SecretRef::new(1, Purpose::RegistryRead, epoch)?;
    KeyPolicy::checked(active, request.version(), false)?.authorize_current(request)
}

pub(super) async fn read_current(
    client: &Client<Authenticated>,
    request: SecretRef,
) -> Result<Kv2Secret<Kv2ServiceConfig>, Refused> {
    let slot = match request.version() {
        1 => "rotation/1",
        2 => "rotation/2",
        _ => return Err(Refused),
    };
    let kv = client.kv2("runasmidja").map_err(|_| Refused)?;
    check_epoch(&kv, request).await?;
    let value = kv.read_version(slot, 1).await.map_err(|_| Refused)?;
    check_epoch(&kv, request).await?;
    Ok(value)
}
