# Phase O3: Guided recipes and optional local assistance

Status: planned. Requirements below are additive to the [common gates](../RELEASE_PLAN.md).

Verification checklists apply only to introduced or retained behavior in the reviewed bounded scope. Record absent later capabilities as pending with numbered owners; contract fixtures never attest their runtime PASS. A prerequisite needed by this pass must be implemented and verified first, rather than deferred. Every future owner still owes its full acceptance before exposure/1.0.

## v0.379.0 — Portable recipe regression cases

**Status:** planned.

**Setup:** baseline 0.378.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Let people save a safe example and see the first step that changed after an edit or upgrade.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Version the synthetic case format with typed fixtures, operation revisions, expected bytes or errors and resource ceilings. Offer explicit local replay, step comparison and a redacted export preview. Keep cases separate from the live workspace and exclude real inputs and secrets by default. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Round-trip native and browser cases, including empty bytes, non-UTF-8 data, revision drift, quota failure and cancellation. Imported cases remain inert. Secret-derived hashes and bytes never appear in a support bundle. Exercise keyboard-only and no-model use, real browser isolation, offline operation, stale results and disclosure canaries. Apply the [assistance contract](../GUIDED_RECIPES.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.379.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.380.0 — Accessible recipe guidance without a model

**Status:** planned.

**Setup:** baseline 0.379.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Let a new user find a suitable operation and understand a failure offline.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Use signed catalogue descriptions, type compatibility, error codes, public synthetic examples and the first failing step to explain choices. Show lossiness, processing location and required capabilities before running. Offer keyboard focus, undo and a reproducible example. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Complete a guided decode, fix an incompatible input, compare two revisions and start over using only keyboard and screen reader. No account, model, persistence, search server or network request is needed. Exercise keyboard-only and no-model use, real browser isolation, offline operation, stale results and disclosure canaries. Apply the [assistance contract](../GUIDED_RECIPES.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.380.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.381.0 — Assistant proposal and privacy contract

**Status:** planned.

**Setup:** baseline 0.380.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Make model suggestions inspectable without giving a model execution authority.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Define an optional provider-neutral port for bounded user questions, signed public catalogue IDs and coarse public error codes. Exclude live data and ambient context. Decode untrusted output as inert text or a versioned allowlisted draft with typed arguments and a workspace generation. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Use a deterministic fake provider to reject unknown operations, nested instructions, duplicate or oversized fields, sensitive arguments, URLs, capability changes and stale generations. Run the entire workbench with this port disabled. Exercise keyboard-only and no-model use, real browser isolation, offline operation, stale results and disclosure canaries. Apply the [assistance contract](../GUIDED_RECIPES.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.381.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.382.0 — Optional local inference pack

**Status:** planned.

**Setup:** baseline 0.381.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Let users opt in to an independently verifiable offline assistant without enlarging the default app.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Admit one separately installed signed data-only model, tokenizer and pinned inference runtime in an isolated network-disabled worker. Show download and memory costs before installation. Limit tokens, memory, CPU, queues and time. Bind model version, license and provenance to the pack. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Test tampering, unsupported devices, offline cold start, low memory, stalled inference, hard termination, removal and zero network fallback. If no provider qualifies, ship the disabled profile with evidence and defer the model. Never mark untested inference as passing. Exercise keyboard-only and no-model use, real browser isolation, offline operation, stale results and disclosure canaries. Apply the [assistance contract](../GUIDED_RECIPES.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.382.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.383.0 — Review and apply suggested recipe edits

**Status:** planned.

**Setup:** baseline 0.382.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Allow people to inspect or dismiss an explanation and draft before changing anything.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Validate drafts against current catalogue and workspace revisions, then show a plain-language step diff, effect labels and missing arguments. Require a deliberate Apply action, retain undo, suppress automatic preview and require a separate Run action under the ordinary policy. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Check stale and revoked operations, prompt injection, cancellation, screen-reader focus, declined edits and concurrent changes. Applying never executes, uploads, persists, grants capability or requests a secret. Exercise keyboard-only and no-model use, real browser isolation, offline operation, stale results and disclosure canaries. Apply the [assistance contract](../GUIDED_RECIPES.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.383.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.384.0 — Assistant disclosure and usefulness assessment

**Status:** planned.

**Setup:** baseline 0.383.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Show whether optional assistance improves a real task safely over the deterministic guide.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Maintain a public synthetic evaluation set and held-out tasks with expected outcomes, unsupported requests, ambiguous instructions and hostile content. Predetermine quality, abstention, latency, memory and accessibility thresholds and compare against guidance without a model. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Inspect messages, storage, network and diagnostics for canaries. Require zero unauthorized actions or disclosures. Failures disable the model. Document completion, wrong suggestions, correction effort, abstention and residual limits for each supported target. Exercise keyboard-only and no-model use, real browser isolation, offline operation, stale results and disclosure canaries. Apply the [assistance contract](../GUIDED_RECIPES.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.384.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.

## v0.385.0 — Integrated profile recovery rehearsal

**Status:** planned.

**Setup:** baseline 0.384.0; verify current upstream sources and record a bounded scope manifest before coding.

**Goal:** Revalidate deployment and offline recovery after optional help and trust changes.

**Scope:** one reviewable pass in this workstream. Split independent remaining implementations before starting if the reconciled inventory exceeds this pass.

**Deliverables:** Repeat packaging, provenance, resource, restoration and unsupported-device checks on the final profile matrix. Exercise model withdrawal, trust-root rollover, policy restoration, provider outage and local data removal. Verify that core transformations remain usable without optional services. Include descriptor/API documentation, negative fixtures, limitations and release notes for the scoped behavior.

**Verification:** Start from a clean browser and host. Run the no-model profile offline, repeat with each admitted pack, revoke one pack and restore from backup. No retry may widen permissions or lower the cryptographic minimum. Record current evidence for every enabled combination before scope freeze. Exercise keyboard-only and no-model use, real browser isolation, offline operation, stale results and disclosure canaries. Apply the [assistance contract](../GUIDED_RECIPES.md). Apply G0–G6 and applicable G7 from the strict gates. Run common gates and record actual commands, targets and evidence; mocks do not prove a real service/browser/provider capability.

**Exit criteria:** the scoped deliverables and verification pass, all required gaps have numbered owners, and security/doc/evidence deltas are reviewed. v0.385.0 implementation stop reached. Run the maintainer’s pentest for this exact source candidate before committing new work.
