use super::{Refused, SecretRef};

/// Snapshot of one purpose's authoritative epoch. Callers must re-read the
/// policy at the commit boundary. This value confers no secret-store access.
pub struct KeyPolicy {
    active: SecretRef,
    recovery: Option<SecretRef>,
}

impl KeyPolicy {
    /// Require a nonzero trusted floor independent of the remote record.
    /// Explicit recovery requires the immediate prior key to meet the same floor.
    pub fn checked(active: SecretRef, floor: u32, allow_recovery: bool) -> Result<Self, Refused> {
        if floor == 0 || active.version() < floor {
            return Err(Refused);
        }
        let recovery = if allow_recovery {
            let previous = active.version().checked_sub(1).ok_or(Refused)?;
            if previous < floor {
                return Err(Refused);
            }
            Some(SecretRef::new(
                active.workspace.get(),
                active.purpose,
                previous,
            )?)
        } else {
            None
        };
        Ok(Self { active, recovery })
    }

    /// New authentication, writes and completion of earlier work all require the active version.
    pub fn authorize_current(&self, request: SecretRef) -> Result<(), Refused> {
        (request == self.active).then_some(()).ok_or(Refused)
    }

    /// Check the compatibility window for an explicit historical recovery read.
    /// Never call this as a fallback after a current-use refusal.
    pub fn authorize_recovery(&self, request: SecretRef) -> Result<(), Refused> {
        (self.recovery == Some(request))
            .then_some(())
            .ok_or(Refused)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::secrets::Purpose;

    #[test]
    fn old_work_cannot_publish_across_promotion() -> Result<(), Refused> {
        let version = |key| SecretRef::new(1, Purpose::RegistryRead, key);
        let before = KeyPolicy::checked(version(2)?, 2, false)?;
        let in_flight = version(2)?;
        before.authorize_current(in_flight)?;
        let promoted = KeyPolicy::checked(version(3)?, 2, true)?;
        assert_eq!(promoted.authorize_current(in_flight), Err(Refused));
        promoted.authorize_recovery(in_flight)?;
        promoted.authorize_current(version(3)?)?;
        for key in [
            version(1)?,
            version(3)?,
            version(4)?,
            SecretRef::new(2, Purpose::RegistryRead, 2)?,
            SecretRef::new(1, Purpose::ValkeyAcl, 2)?,
        ] {
            assert_eq!(promoted.authorize_recovery(key), Err(Refused));
        }
        let retired = KeyPolicy::checked(version(3)?, 3, false)?;
        assert_eq!(retired.authorize_recovery(in_flight), Err(Refused));
        Ok(())
    }

    #[test]
    fn no_unknown_floor_downgrade_or_wrap() -> Result<(), Refused> {
        for (now, floor, restore, accepted) in [
            (1, 0, false, false),
            (1, 1, true, false),
            (1, 2, false, false),
            (u32::MAX - 1, u32::MAX, true, false),
            (5, 5, true, false),
            (5, 5, false, true),
            (5, 4, true, true),
            (u32::MAX, u32::MAX, true, false),
            (u32::MAX, u32::MAX - 1, true, true),
            (u32::MAX, u32::MAX, false, true),
        ] {
            let active = SecretRef::new(1, Purpose::RegistryRead, now)?;
            assert_eq!(KeyPolicy::checked(active, floor, restore).is_ok(), accepted);
        }
        Ok(())
    }
}
