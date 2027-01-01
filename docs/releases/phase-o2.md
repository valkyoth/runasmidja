# Phase O2: Post-quantum migration and trust

Status: planned. Requirements below are additive to the [common gates](../RELEASE_PLAN.md).

Verification checklists apply only to introduced or retained behavior in the reviewed bounded scope. Record absent later capabilities as pending with numbered owners; contract fixtures never attest their runtime PASS. A prerequisite needed by this pass must be implemented and verified first, rather than deferred. Every future owner still owes its full acceptance before exposure/1.0.

## v0.372.0 — Cryptographic inventory and migration profiles

**Status:** planned.

**Setup:** baseline 0.371.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Let an operator see exactly which protections a deployment can claim.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Reconcile the early inventory with deployed binaries and negotiated protocols. Record purpose, data lifetime, trust anchor, key owner, replacement path and deadline for each dependency. Publish separate compatibility and required-protection policies with one minimum per purpose. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Remove or mislabel one service hop, signing root, retained backup or provider. The assessment must detect each gap. A hybrid connection cannot make a classical certificate or stored envelope pass. Record the exact suite, role, provider, target and negative results. Keep unsupported paths disabled. Apply the [migration policy](../POST_QUANTUM.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.372.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.373.0 — ML-KEM provider qualification

**Status:** planned.

**Setup:** baseline 0.372.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Qualify one maintained standard key-establishment implementation for the declared host boundary.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Bind FIPS 203 ML-KEM-768 to a reviewed provider adapter with opaque handles and explicit parameter, purpose and version IDs. Keep private keys and shared secrets out of recipe values. Adopt a standard protocol for any use of the shared secret. No custom combiner or live browser key custody. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Use independent published vectors and a second implementation for interoperability. Check input sizes, provider failure, entropy denial, scratch limits and cleanup. External protocol failures release no unauthenticated data or decapsulation diagnostics. Record the exact suite, role, provider, target and negative results. Keep unsupported paths disabled. Apply the [migration policy](../POST_QUANTUM.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.373.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.374.0 — ML-DSA signature provider qualification

**Status:** planned.

**Setup:** baseline 0.373.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Allow independent verification of a maintained post-quantum signature implementation.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Admit one FIPS 204 ML-DSA profile with an exact encoding, context, key usage and trust binding. Keep signing behind an approved nonexportable key service. Verify on every claimed distribution target. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Cross-verify independent fixtures. Reject altered context, purpose, payload, parameter set, untrusted or revoked keys and unsupported formats. Measure signature size, verification cost and bounded batch failure. Record the exact suite, role, provider, target and negative results. Keep unsupported paths disabled. Apply the [migration policy](../POST_QUANTUM.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.374.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.375.0 — Hybrid transport interoperability

**Status:** planned.

**Setup:** baseline 0.374.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Show the protection actually negotiated on each TLS connection.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Qualify TLS 1.3 X25519MLKEM768 under RFC 10024 on supported peers. Exercise browser to Fluxheim, direct server, proxy upstream and every service or outbound hop separately. Keep policy enforcement at an endpoint that can observe the handshake. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Test fresh connections, retry, resumption, proxies, fragmented handshakes, timeout and incompatible peers. Required hybrid connections reject classical negotiation, unproved resumptions and fallback. Record any compatibility exceptions by hop. Record the exact suite, role, provider, target and negative results. Keep unsupported paths disabled. Apply the [migration policy](../POST_QUANTUM.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.375.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.376.0 — Peer authentication and trust rollover

**Status:** planned.

**Setup:** baseline 0.375.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Distinguish key establishment from server, client and workload authentication.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Exercise approved certificate and workload trust profiles with versioned root sets, purpose-separated keys, overlapping renewal and emergency withdrawal. Identify external classical-only issuers explicitly. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Test wrong name, issuer, algorithm, purpose, dates, stale trust store and revoked intermediate on both proxy legs and service clients. Deny a required profile when a peer or a managed issuer cannot meet it. Record the exact suite, role, provider, target and negative results. Keep unsupported paths disabled. Apply the [migration policy](../POST_QUANTUM.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.376.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.377.0 — Stored-data migration and recovery

**Status:** planned.

**Setup:** baseline 0.376.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Keep long-lived exports, backups and private artifacts recoverable during a key transition.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Use supported versioned envelopes and authenticated metadata. Select rewrap or fresh encryption according to actual key exposure. Journal an interruptible migration, verify restored data, bound old-key access and record expiry of historical copies outside project control. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Restore a pre-transition backup in isolation. Interrupt at every commit boundary, retry without loss, reject old writes and reject rolled-back policy. Reconcile all retained copies before retiring a key. Record the exact suite, role, provider, target and negative results. Keep unsupported paths disabled. Apply the [migration policy](../POST_QUANTUM.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.377.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.378.0 — Independent dual-signature release verification

**Status:** planned.

**Setup:** baseline 0.377.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Keep an independently distributed verifier able to reject a stripped or downgraded release.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Bind classical and ML-DSA signatures to the same canonical manifest, release identity, artifact set, policy epoch and expiry. Pin independent roots outside the served application. Include offline packs, plugins and any optional model. Keep the existing Git tag as separate source history. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Require both signatures for the dual profile. Test stripping, mismatched manifests, stale epochs, substituted roots, compromised-key recovery, new device bootstrap and disconnected verification. Record the exact suite, role, provider, target and negative results. Keep unsupported paths disabled. Apply the [migration policy](../POST_QUANTUM.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.378.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.
