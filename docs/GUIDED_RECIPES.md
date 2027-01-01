# Guided recipes and optional assistance

The [v0.14.0 decoder](releases/v0.14.0-scope.md) implements the editable
hex example. Recipe guidance and model support remain plans.

A first-time visitor should be able to run an example, fix
a mistake and explain the result without an account or a model. An experienced
user should be able to compare an edited recipe with a known case, see where
it first changed and share a small reproducible example safely.

## Three useful workflows

| User task | Interaction | Evidence |
| --- | --- | --- |
| Understand unfamiliar data | Open a built-in example, inspect input and expected types, then explicitly run one step | v0.14 shows local execution, v0.23 supplies reviewed examples and v0.41 measures first use |
| Repair a broken recipe | Select the first failing step, see its expected input and a safe correction, undo or replay locally | v0.86 and v0.96 expose bounded provenance. v0.380 checks recovery without AI |
| Share a reproducible problem | Build a synthetic test case, preview what leaves the device and export just that case | v0.99 and v0.379 check local save, revision drift, comparison, deletion and redaction |

For a strict hex example, use the public input `48656c6c6f`. Show the five
resulting bytes and an optional UTF-8 view of “Hello”. Remove the final digit
in a copy. Highlight the incomplete last byte, explain that the final digit
has no partner and let the user restore the example. Do not repair the value
automatically. If a signed example changes semantics, display its old and
new operation revisions and identify the first different step.

A case includes a format version, reviewed fixture ID or deliberately
supplied public synthetic data, typed ports, ordered steps and operation
revisions, explicit parameters, resource ceilings and expected bytes or a
stable error code. It may include expected results for individual steps.
Keep inputs, output and the expected value independently editable. Use exact
bytes for small cases and explicit bounded comparisons for larger cases.
A test generated from the current result is labeled as a snapshot until a
human or independent source verifies it. A snapshot alone cannot establish
correctness.

Deny case creation from sensitive inputs or descendants. Begin with an empty
export containing only reviewed synthetic fields. Show exactly what a file
will contain. Do not include live examples, filenames, URLs, credentials,
secret references, personal labels, data-derived hashes, lengths or traces.
Validate version, total size, cost and installed operations again on import.
Require a deliberate **Run case** action. A failing import leaves the current
workspace untouched.

## Help before inference

Use the versioned operation catalogue to answer “What does this step expect?”
and “Why did my next step fail?” locally. Filter by type, direction, installed
pack and capability. Show deterministic reasons, lossiness, execution location
and a link into reviewed local help. A missing operation offers a supported
manual path. This remains the primary experience on small devices.

Make every action available without dragging or a pointing device. Keep input,
expected output, differences and error positions accessible as text. Announce
progress and failures, restore focus after dismissing a suggestion and keep
undo available. Verify with real keyboards and screen readers against the
[WCAG 2.2](https://www.w3.org/TR/WCAG22/) AA target. Measure time to first
useful result, wrong edits and recovery effort on the same public tasks before
comparing any model.

## Optional local assistant

The product can offer **Explain an operation**, **Suggest a step** and
**Show a synthetic example**. Start disabled. Help works when the model is
missing, revoked, too large, unsupported or declined. No installation on
page load, provider account, network fallback or background suggestion.

1. **Ask.** Offer an empty question field with a short warning to use a
   synthetic description. The user can choose public operation IDs and an
   error-code category. Show the exact context first. No ambient chat history,
   DOM, clipboard, selected bytes, output, recipe, argument values, filenames,
   model-generated summaries of private data, workspace metadata, secret
   handles, logs, shared collections or search results enter this channel.
   Treat a question as private even when the user types it deliberately.
2. **Generate.** The app passes a bounded request to an isolated local worker.
   A reviewed help index contains only signed public catalogue material.
   Keep the model outside the transformation scheduler. Grant no tools, shell,
   network, WASI, filesystem, persistent storage, user session, OpenBao access
   or authority to install providers. Deny a profile when workers cannot
   enforce the required separation. Do not let a compromised model or model
   parser inherit the main application's origin privileges.
3. **Validate.** A separate deterministic validator treats every response as
   untrusted. Render plain text only. Permit a bounded list of proposed
   operation IDs, revisions and reviewed enum or numeric arguments. The
   first profile allows only pure, local, non-secret operations. Reject links,
   scripts, instructions for tools, raw literals, plugin IDs, secret arguments,
   executable expressions, loops, capability changes, unknown fields and
   ambiguous encodings. Validate by the same descriptors and budgets as
   hand-authored recipes. Resolve citations only to known local help IDs.
4. **Review.** The trusted app binds the proposal to the request ID, workspace
   revision, catalogue digest and policy epoch. The model cannot issue this
   binding. Show the insertion point, step diff, effects, missing inputs,
   possible information loss and an **Apply** or **Dismiss** choice. Editing,
   closing, revocation or cancellation invalidates outstanding replies.
5. **Apply, then run.** Apply creates an undoable draft and suppresses automatic
   preview. A separate **Run** revalidates the current plan and permissions.
   Application never grants privileges, signs, saves, uploads or copies data.
   Replaying the saved recipe requires no model or conversation.

For example, “How do I display hexadecimal text?” could propose a strict
hex decoder followed by a UTF-8 viewer, using catalogue IDs for the installed
revisions. The viewer can report invalid UTF-8 and preserve the decoded bytes.
The visitor sees this proposed change before any data is processed.

### Packaging and runtime

Keep the proposal schema in a small portable crate with bounded parsing.
Keep model runtime types inside a separately reviewed host adapter. The
facade and ordinary browser build have no inference dependency. No provider
or model is selected in this pass.

Qualify the first local pack in the independently verified
[offline profile](BROWSER_SECURITY_PROFILES.md). Distribute it separately
with expected size, device requirements, signatures, manifest, tokenizer,
runtime, licenses, provenance, SBOM, revocation and removal instructions.
Use a data-only format and reject executable model extensions. The verified
launcher checks the pack before processing. Preserve `connect-src 'none'`.
No default service worker, remote loader or sharing of browser storage.
A worker alone cannot protect data from a compromised owning page.

Set hard limits before the first runtime trial. Start with a proposed 1 KiB
UTF-8 question, eight public IDs, one queued request, one active inference,
a 4 KiB response, at most four proposed steps and no automatic retries.
Bound input and output tokens separately. Record a device-specific memory,
model-size, GPU/CPU, wall-clock and termination budget before admitting any
device. Charge model weights, context cache and intermediate tensors against
the host's aggregate budget. Keep capacity reserved for the workbench. Stop
and discard the worker after cancellation, excess work or an invalid reply.
Clear transient context on reset and do not claim guaranteed RAM erasure.

### Qualification and exit

[O3](releases/phase-o3.md) owns v0.379.0–v0.385.0. Use the same held-out
public tasks for help with and without a model. Predeclare sample counts,
minimum useful completion and maximum incorrect suggestions, latency,
memory and correction effort. Include ambiguous and unsupported questions.
Record model and runtime revisions. Keep the model off if it adds no
measured benefit or misses a target.

Require zero unauthorized effects and zero disclosure canaries. Put distinct
canaries in each excluded surface and inspect messages, output, storage,
network, crashes and diagnostics. Test altered packs, malicious retrieved
text, hidden instructions, malformed model output, interrupt during apply,
edit conflicts, delayed replies after reset, unplugged network, revoked
models and JS-disabled or unsupported hardware paths as applicable. Verify
the disabled build has no model code, background fetches or inference costs.
A failed pack is removed from the shipping matrix. The disabled experience
still needs its own assessment. See OWASP guidance on
[prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)
and [excessive agency](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/).

## Conditional remote assistance

These post-1.0 proposals require explicit product approval, measured demand
and an approved provider agreement. Only a separate explicit-remote application
may offer them. A local session can never switch to it or populate its form.
The website and ordinary API must remain usable without it.

| Version | Setup and goal | Deliverables | Verification and exit |
| --- | --- | --- | --- |
| v1.5.0 | Start from the approved offline contract and determine whether any disclosure is acceptable | Separate remote origin, public-ID-only request schema, tenant policy, preview, retention, training, residency and deletion terms | No data transfer in this pass. Test cross-origin and consent denials. Require an exact-source pentest before enabling the next pass |
| v1.6.0 | Admit one provider for a private synthetic pilot | Explicit per-request destination and cost consent, server-side egress allowlist, short-lived credentials through OpenBao, quotas, cancellation and no prompt logging | Verify real TLS identity, redirected destination denial, key rotation, outage, refusal and billing caps. Require exact-source pentest |
| v1.7.0 | Decide availability for the qualified provider and tenant profiles | Reuse the inert proposal validator, publish current model and processing terms, support immediate disablement | Repeat usefulness and disclosure tests, independent privacy review, deletion drill and exact-source pentest. Keep unavailable where proof is incomplete |

The remote profile never receives live workspace data or arbitrary text
from a local question. Start with explicit public catalogue IDs and predefined
question types. No project credential is placed in a browser or model prompt.
