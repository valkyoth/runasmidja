//! Project references are internal routing metadata, never user recipe arguments.
//!
//! The trusted supervisor supplies authority independently of each requested
//! reference. An adapter must verify the live grant and the immutable object.
//! The lease here is a shorter delivery deadline, not proof of authorization.
use core::{fmt, future::Future, num::NonZeroU32};

mod policy;
pub use policy::KeyPolicy;

/// One refusal for missing, expired, malformed, unauthorized or unavailable data.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Refused;

/// The complete set of approved credential uses. No arbitrary secret lookup.
#[derive(Clone, Copy, Eq, PartialEq)]
pub enum Purpose {
    /// PostgreSQL application SCRAM-SHA-256 login.
    PostgresScramSha256,
    /// Valkey application ACL authentication.
    ValkeyAcl,
    /// Read-only bearer credential for one trusted Cargo registry.
    RegistryRead,
}

/// Internal, non-authorizing reference to a specific credential revision.
#[derive(Clone, Copy, Eq, PartialEq)]
pub struct SecretRef {
    workspace: NonZeroU32,
    purpose: Purpose,
    version: NonZeroU32,
}

impl SecretRef {
    /// Only explicit nonzero workspace and key versions are meaningful.
    pub fn new(workspace: u32, purpose: Purpose, version: u32) -> Result<Self, Refused> {
        Ok(Self {
            workspace: NonZeroU32::new(workspace).ok_or(Refused)?,
            purpose,
            version: NonZeroU32::new(version).ok_or(Refused)?,
        })
    }

    /// The algorithm or protocol selected for this credential.
    pub const fn purpose(self) -> Purpose {
        self.purpose
    }

    /// Exact key version. Never a selector for the latest value.
    pub const fn version(self) -> u32 {
        self.version.get()
    }
}

impl fmt::Debug for SecretRef {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        out.write_str("SecretRef(..)")
    }
}

/// Single-use delivery window, relative to the supervisor's monotonic clock.
/// Cannot be cloned or reset after an attempted delivery.
///
/// ```compile_fail
/// use runasmidja_ports::secrets::{Lease, SecretRef};
/// fn replay(lease: Lease, reference: SecretRef) {
///     let _ = lease.deliver(reference, 0, b"example", |_| Ok(()));
///     let _ = lease.deliver(reference, 0, b"example", |_| Ok(()));
/// }
/// ```
pub struct Lease {
    grant: SecretRef,
    deadline_ms: u64,
}

/// Metadata at delivery time. Carries neither the credential nor authority to read again.
#[derive(Eq, PartialEq)]
pub struct Receipt {
    reference: SecretRef,
    remaining_ms: u64,
}

impl Receipt {
    /// Verify that the delivered version and purpose were exactly the ones requested.
    pub fn matches(&self, expected: SecretRef) -> bool {
        self.reference == expected
    }

    /// Remaining delivery window when the consumer was entered. Never a cache TTL.
    pub const fn remaining_ms(&self) -> u64 {
        self.remaining_ms
    }
}

/// Borrow available only during the approved synchronous consumption step.
///
/// ```compile_fail
/// use runasmidja_ports::secrets::Material;
/// fn log(material: Material<'_>) {
///     println!("{material:?}");
/// }
/// ```
///
/// ```compile_fail
/// use runasmidja_ports::secrets::Material;
/// fn retain<'a>(material: Material<'a>) -> Option<&'a [u8]> {
///     let mut escaped = None;
///     material.expose_to(|bytes| { escaped = Some(bytes); Ok(()) }).ok()?;
///     escaped
/// }
/// ```
pub struct Material<'a>(&'a [u8]);

impl Material<'_> {
    /// Explicit secret access for a trusted adapter. Do not retain, log or forward it.
    pub fn expose_to(
        self,
        consume: impl FnOnce(&[u8]) -> Result<(), Refused>,
    ) -> Result<(), Refused> {
        consume(self.0)
    }
}

impl Lease {
    /// Bind an independently approved reference to a positive window up to ten seconds.
    pub fn new(grant: SecretRef, budget_ms: u32) -> Result<Self, Refused> {
        if !(1..=10_000).contains(&budget_ms) {
            return Err(Refused);
        }
        Ok(Self {
            grant,
            deadline_ms: u64::from(budget_ms),
        })
    }

    /// Check before contacting a service. The host measures time from grant acceptance.
    pub fn check(&self, request: SecretRef, elapsed_ms: u64) -> Result<(), Refused> {
        if self.grant != request || elapsed_ms >= self.deadline_ms {
            return Err(Refused);
        }
        Ok(())
    }

    /// Recheck authority and lifetime immediately before one bounded delivery.
    /// The caller validates the service-specific format before entering here.
    pub fn deliver(
        self,
        request: SecretRef,
        elapsed_ms: u64,
        bytes: &[u8],
        consumer: impl FnOnce(Material<'_>) -> Result<(), Refused>,
    ) -> Result<Receipt, Refused> {
        self.check(request, elapsed_ms)?;
        if !(1..=4096).contains(&bytes.len()) {
            return Err(Refused);
        }
        consumer(Material(bytes))?;
        Ok(Receipt {
            reference: request,
            remaining_ms: self.deadline_ms - elapsed_ms,
        })
    }
}

/// One grant and one consumer. The adapter verifies its source before borrowing material.
pub trait SecretStore {
    /// Reject mismatches before acquisition and recheck timing at delivery.
    fn deliver(
        self,
        request: SecretRef,
        consumer: impl FnOnce(Material<'_>) -> Result<(), Refused>,
    ) -> impl Future<Output = Result<Receipt, Refused>>;
}

#[cfg(test)]
mod tests {
    use super::*;
    use Purpose::{PostgresScramSha256 as Postgres, RegistryRead as Build, ValkeyAcl as Cache};

    #[test]
    fn exact_binding_across_every_dimension() -> Result<(), Refused> {
        let bound = SecretRef::new(1, Postgres, 1)?;
        for space in [0, 1, 2, u32::MAX] {
            for purpose in [Postgres, Build, Cache] {
                for version in [0, 1, 2, u32::MAX] {
                    let result = SecretRef::new(space, purpose, version);
                    if space == 0 || version == 0 {
                        assert_eq!(result, Err(Refused));
                        continue;
                    }
                    let request = result?;
                    let allowed = space == 1 && purpose == Postgres && version == 1;
                    let lease = Lease::new(bound, 10)?;
                    assert_eq!(lease.check(request, 0).is_ok(), allowed);
                    let mut called = false;
                    let delivered = lease.deliver(request, 9, b"x", |_| {
                        called = true;
                        Ok(())
                    });
                    assert_eq!(delivered.is_ok(), allowed);
                    assert_eq!(called, allowed);
                }
            }
        }
        Ok(())
    }

    #[test]
    fn verify_again_after_resolution() -> Result<(), Refused> {
        let reference = SecretRef::new(1, Cache, 2)?;
        for invalid in [0, 10_001, u32::MAX] {
            assert!(Lease::new(reference, invalid).is_err());
        }
        for now in [10_000, 10_001, u64::MAX] {
            let lease = Lease::new(reference, 10_000)?;
            lease.check(reference, 0)?;
            let mut called = false;
            assert!(
                lease
                    .deliver(reference, now, b"x", |_| {
                        called = true;
                        Ok(())
                    })
                    .is_err()
            );
            assert!(!called);
        }
        Ok(())
    }

    #[test]
    fn exact_delivery_limits_and_receipt() -> Result<(), Refused> {
        let request = SecretRef::new(24, Build, 3)?;
        for bytes in [&[][..], &[1; 4097]] {
            let mut called = false;
            assert!(
                Lease::new(request, 10)?
                    .deliver(request, 0, bytes, |_| {
                        called = true;
                        Ok(())
                    })
                    .is_err()
            );
            assert!(!called);
        }
        let receipt = Lease::new(request, 10)?.deliver(request, 9, &[1; 4096], |secret| {
            secret.expose_to(|bytes| {
                if bytes == [1; 4096] {
                    Ok(())
                } else {
                    Err(Refused)
                }
            })
        })?;
        assert!(receipt.matches(request));
        assert!(!receipt.matches(SecretRef::new(24, Build, 2)?));
        assert_eq!(receipt.remaining_ms(), 1);
        assert!(
            Lease::new(request, 1)?
                .deliver(request, 0, b"x", |_| Err(Refused))
                .is_err()
        );
        Ok(())
    }
}
