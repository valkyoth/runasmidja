"""Add prerequisites to existing owners and qualify them before scope freeze."""

PHASES = {
    'O2': ('Post-quantum migration and trust',
           'Record the exact suite, role, provider, target and negative results. Keep unsupported paths disabled. '
           'Apply the [migration policy](../POST_QUANTUM.md).'),
    'O3': ('Guided recipes and optional local assistance',
           'Exercise keyboard-only and no-model use, real browser isolation, offline operation, stale results and '
           'disclosure canaries. Apply the [assistance contract](../GUIDED_RECIPES.md).'),
}

# Version, phase, title, user-visible outcome, implementation, qualifying observations.
PASSES = [
    (372, 'O2', 'Cryptographic inventory and migration profiles',
     'Let an operator see exactly which protections a deployment can claim.',
     'Reconcile the early inventory with deployed binaries and negotiated protocols. Record purpose, data '
     'lifetime, trust anchor, key owner, replacement path and deadline for each dependency. Publish separate '
     'compatibility and required-protection policies with one minimum per purpose.',
     'Remove or mislabel one service hop, signing root, retained backup or provider. The assessment must detect '
     'each gap. A hybrid connection cannot make a classical certificate or stored envelope pass.'),
    (373, 'O2', 'ML-KEM provider qualification',
     'Qualify one maintained standard key-establishment implementation for the declared host boundary.',
     'Bind FIPS 203 ML-KEM-768 to a reviewed provider adapter with opaque handles and explicit parameter, '
     'purpose and version IDs. Keep private keys and shared secrets out of recipe values. Adopt a standard '
     'protocol for any use of the shared secret. No custom combiner or live browser key custody.',
     'Use independent published vectors and a second implementation for interoperability. Check input sizes, '
     'provider failure, entropy denial, scratch limits and cleanup. External protocol failures release no '
     'unauthenticated data or decapsulation diagnostics.'),
    (374, 'O2', 'ML-DSA signature provider qualification',
     'Allow independent verification of a maintained post-quantum signature implementation.',
     'Admit one FIPS 204 ML-DSA profile with an exact encoding, context, key usage and trust binding. Keep '
     'signing behind an approved nonexportable key service. Verify on every claimed distribution target.',
     'Cross-verify independent fixtures. Reject altered context, purpose, payload, parameter set, untrusted or '
     'revoked keys and unsupported formats. Measure signature size, verification cost and bounded batch failure.'),
    (375, 'O2', 'Hybrid transport interoperability',
     'Show the protection actually negotiated on each TLS connection.',
     'Qualify TLS 1.3 X25519MLKEM768 under RFC 10024 on supported peers. Exercise browser to Fluxheim, direct '
     'server, proxy upstream and every service or outbound hop separately. Keep policy enforcement at an '
     'endpoint that can observe the handshake.',
     'Test fresh connections, retry, resumption, proxies, fragmented handshakes, timeout and incompatible '
     'peers. Required hybrid connections reject classical negotiation, unproved resumptions and fallback. '
     'Record any compatibility exceptions by hop.'),
    (376, 'O2', 'Peer authentication and trust rollover',
     'Distinguish key establishment from server, client and workload authentication.',
     'Exercise approved certificate and workload trust profiles with versioned root sets, purpose-separated '
     'keys, overlapping renewal and emergency withdrawal. Identify external classical-only issuers explicitly.',
     'Test wrong name, issuer, algorithm, purpose, dates, stale trust store and revoked intermediate on both '
     'proxy legs and service clients. Deny a required profile when a peer or a managed issuer cannot meet it.'),
    (377, 'O2', 'Stored-data migration and recovery',
     'Keep long-lived exports, backups and private artifacts recoverable during a key transition.',
     'Use supported versioned envelopes and authenticated metadata. Select rewrap or fresh encryption according '
     'to actual key exposure. Journal an interruptible migration, verify restored data, bound old-key access '
     'and record expiry of historical copies outside project control.',
     'Restore a pre-transition backup in isolation. Interrupt at every commit boundary, retry without loss, '
     'reject old writes and reject rolled-back policy. Reconcile all retained copies before retiring a key.'),
    (378, 'O2', 'Independent dual-signature release verification',
     'Keep an independently distributed verifier able to reject a stripped or downgraded release.',
     'Bind classical and ML-DSA signatures to the same canonical manifest, release identity, artifact set, '
     'policy epoch and expiry. Pin independent roots outside the served application. Include offline packs, '
     'plugins and any optional model. Keep the existing Git tag as separate source history.',
     'Require both signatures for the dual profile. Test stripping, mismatched manifests, stale epochs, '
     'substituted roots, compromised-key recovery, new device bootstrap and disconnected verification.'),
    (379, 'O3', 'Portable recipe regression cases',
     'Let people save a safe example and see the first step that changed after an edit or upgrade.',
     'Version the synthetic case format with typed fixtures, operation revisions, expected bytes or errors '
     'and resource ceilings. Offer explicit local replay, step comparison and a redacted export preview. '
     'Keep cases separate from the live workspace and exclude real inputs and secrets by default.',
     'Round-trip native and browser cases, including empty bytes, non-UTF-8 data, revision drift, quota '
     'failure and cancellation. Imported cases remain inert. Secret-derived hashes and bytes never appear '
     'in a support bundle.'),
    (380, 'O3', 'Accessible recipe guidance without a model',
     'Let a new user find a suitable operation and understand a failure offline.',
     'Use signed catalogue descriptions, type compatibility, error codes, public synthetic examples and '
     'the first failing step to explain choices. Show lossiness, processing location and required capabilities '
     'before running. Offer keyboard focus, undo and a reproducible example.',
     'Complete a guided decode, fix an incompatible input, compare two revisions and start over using only '
     'keyboard and screen reader. No account, model, persistence, search server or network request is needed.'),
    (381, 'O3', 'Assistant proposal and privacy contract',
     'Make model suggestions inspectable without giving a model execution authority.',
     'Define an optional provider-neutral port for bounded user questions, signed public catalogue IDs and '
     'coarse public error codes. Exclude live data and ambient context. Decode untrusted output as inert '
     'text or a versioned allowlisted draft with typed arguments and a workspace generation.',
     'Use a deterministic fake provider to reject unknown operations, nested instructions, duplicate or '
     'oversized fields, sensitive arguments, URLs, capability changes and stale generations. Run the entire '
     'workbench with this port disabled.'),
    (382, 'O3', 'Optional local inference pack',
     'Let users opt in to an independently verifiable offline assistant without enlarging the default app.',
     'Admit one separately installed signed data-only model, tokenizer and pinned inference runtime in an '
     'isolated network-disabled worker. Show download and memory costs before installation. Limit tokens, '
     'memory, CPU, queues and time. Bind model version, license and provenance to the pack.',
     'Test tampering, unsupported devices, offline cold start, low memory, stalled inference, hard termination, '
     'removal and zero network fallback. If no provider qualifies, ship the disabled profile with evidence '
     'and defer the model. Never mark untested inference as passing.'),
    (383, 'O3', 'Review and apply suggested recipe edits',
     'Allow people to inspect or dismiss an explanation and draft before changing anything.',
     'Validate drafts against current catalogue and workspace revisions, then show a plain-language step diff, '
     'effect labels and missing arguments. Require a deliberate Apply action, retain undo, suppress automatic '
     'preview and require a separate Run action under the ordinary policy.',
     'Check stale and revoked operations, prompt injection, cancellation, screen-reader focus, declined edits '
     'and concurrent changes. Applying never executes, uploads, persists, grants capability or requests a secret.'),
    (384, 'O3', 'Assistant disclosure and usefulness assessment',
     'Show whether optional assistance improves a real task safely over the deterministic guide.',
     'Maintain a public synthetic evaluation set and held-out tasks with expected outcomes, unsupported '
     'requests, ambiguous instructions and hostile content. Predetermine quality, abstention, latency, memory '
     'and accessibility thresholds and compare against guidance without a model.',
     'Inspect messages, storage, network and diagnostics for canaries. Require zero unauthorized actions or '
     'disclosures. Failures disable the model. Document completion, wrong suggestions, correction effort, '
     'abstention and residual limits for each supported target.'),
    (385, 'O3', 'Integrated profile recovery rehearsal',
     'Revalidate deployment and offline recovery after optional help and trust changes.',
     'Repeat packaging, provenance, resource, restoration and unsupported-device checks on the final profile '
     'matrix. Exercise model withdrawal, trust-root rollover, policy restoration, provider outage and local '
     'data removal. Verify that core transformations remain usable without optional services.',
     'Start from a clean browser and host. Run the no-model profile offline, repeat with each admitted pack, '
     'revoke one pack and restore from backup. No retry may widen permissions or lower the cryptographic '
     'minimum. Record current evidence for every enabled combination before scope freeze.'),
]

# These are early design or implementation obligations. Final qualification never
# retroactively authorizes deploying a provider or releasing untrusted output.
EARLY = {
    11: ('Service lifecycle harness',
         'Record both Fluxheim transport legs and identify the component that can attest each negotiated '
         'protocol. Absence of TLS in a private test is explicit. No post-quantum deployment claim.'),
    12: ('Freshness and supply-chain controls',
         'Start a cryptographic inventory of trust roots, purposes, data lifetimes, providers and supported '
         'replacement paths, including build tools and dependencies. Include vendor advisories and standards '
         'errata in periodic review.'),
    14: ('Executable seed',
         'Ship a built-in synthetic example and a clear local processing indicator. Test explicit run, reset, '
         'keyboard use and understandable invalid-input feedback without network or account. Keep the local client separate from rendering.'),
    15: ('Reference baseline',
         'Reconcile the preserved reference with the monitored upstream tag and commit, including changed '
         'defaults, operations and removals. Record decisions independently of upstream freshness.'),
    16: ('Application contracts',
         'Reserve versioned suite, parameter, purpose, key and policy identifiers without exposing provider '
         'types. Keep explanation and draft validation separate from execution, publication and capabilities. '
         'Define the Web API use cases before UI bindings. Record versioned wire examples and run an independent client.'),
    18: ('Application secret references',
         'Bind a reference to algorithm purpose and key version. Never expose raw key material, identifiers '
         'or secret-derived diagnostics to help, analytics, cache or search.'),
    19: ('Secret rotation lifecycle',
         'Separate old read compatibility from new write policy. Prove restoration before retiring keys and '
         'reject rollback below the policy epoch.'),
    23: ('Operation descriptors',
         'Define reviewed public examples, stable error codes, input/output types, lossiness and capability '
         'labels for deterministic guidance. Do not copy imported or user-authored text into trusted help.'),
    27: ('Browser privacy and secret publication',
         'Include optional help, model messages, local history, crash reports, hashes and clipboard in '
         'disclosure tests. Disable assistant access to workspace content and imported metadata.'),
    28: ('First browser workbench',
         'Provide a no-account example, clear/reset, visible processing location and plain error recovery. '
         'Show irreversible changes before execution. Imported content never triggers a run or model request. '
         'Bind the page to the application client. Keep service providers outside the UI.'),
    29: ('Loopback API host',
         'Check in the first OpenAPI subset and executable HTTP examples. Match operation IDs, requests, errors '
         'and results between local and HTTP clients. Expose no undocumented website-only hosted routes.'),
    30: ('Pack manifest and resource contract',
         'Reserve separate signed model/tokenizer manifests and resource budgets. No automatic download or '
         'default inference dependency. Pin the verifier policy independently of the manifest.'),
    35: ('Cryptographic-provider feasibility',
         'Measure maintained FIPS 203 and FIPS 204 provider support, target restrictions and size ceilings. '
         'Inventory FIPS 205 as a potential separate fallback only after independent qualification.'),
    41: ('Usable vertical alpha',
         'Demonstrate a synthetic input, a successful recipe, an intentionally invalid step and recovery. '
         'Publish keyboard and screen-reader results, time to first useful output and disclosure checks. '
         'Run the Web API guide from a fresh clone using an independent HTTP client.'),
    86: ('Execution provenance',
         'Version per-step status and safe error identifiers to enable local replay comparisons. Keep '
         'sensitive values, lengths and digests out of shareable explanations.'),
    89: ('Recipe editing',
         'Support explicit draft preview and reversible edits bound to the workspace revision. Model drafts '
         'and imported recipes never enter automatic preview.'),
    96: ('Debugging controls',
         'Identify the first differing step with aligned local views, exact offsets when available and a '
         'safe recovery action. Redact sensitive details by default.'),
    98: ('Multiple inputs and batches',
         'Test mixed drag items with missing file entries and keyboard import. Ignore non-file entries without following links.'),
    99: ('Local recipe library',
         'Give recipes optional, explicitly saved synthetic examples with expected results. Provide local '
         'export preview and deletion with no cloud or account dependency.'),
    101: ('Offline packaging',
          'Version independent root sets, signer roles, policy epoch and anti-rollback metadata now. Support '
          'more than one required signature per manifest. Do not trust a verifier supplied only by the origin.'),
    103: ('Public API specification',
          'Evolve the loopback OpenAPI subset. Require bidirectional route coverage, schema compatibility checks, '
          'stable operation IDs, safe problem responses and a versioning and migration guide for independent clients.'),
    108: ('Database TLS seam',
          'Record actual negotiated groups and authentication separately. Enforce required profiles at the '
          'connection boundary and reject an unsupported policy before sending credentials.'),
    130: ('Service TLS deployment policy',
          'Implement separate transport and authentication policy per hop. Test TLS 1.3 hybrid negotiation '
          'with maintained providers where available and mandatory failure for unsupported required profiles.'),
    131: ('OpenBao production recovery custody',
          'Inventory seal, wrapping keys, recovery materials, SDK trust, service credentials and signer '
          'capabilities. Document classical dependencies and test revocation and trust migration.'),
    133: ('Server security gate',
          'The remote website and independent clients use the same Web API. Test their respective session and '
          'token rules with shared object-level denial and quota cases. '
          'Block each claimed deployment profile until the exact peers, auth, recovery and downgrade '
          'denials pass. A default classical profile must disclose every remaining limitation.'),
    173: ('Crypto provider boundary',
          'Keep offline analysis operations distinct from operational cryptography. Verify versioned key '
          'roles, standard provider APIs, memory ceilings, cleanup and disabled unsupported profiles.'),
    208: ('Modern crypto qualification',
          'Require independent vectors and interoperability for each admitted modern provider. Reject '
          'unavailable algorithms without fallback. Migration-specific deployment evidence remains separate.'),
    266: ('Certificate-bundle parsing delta',
          'Use the v0.15.0 v11.7.0 record and its ten bundle recipe references. Test ordered bounded display, '
          'per-certificate failures and the absence of implicit trust decisions.'),
    286: ('Public-key qualification',
          'Distinguish inspection, signature validity, chain trust and policy acceptance for each key type. '
          'Preserve historical parsing without enabling obsolete operational signers.'),
    293: ('Packet and protocol extraction',
          'Reproduce bounded Protobuf malformed-input offsets from the selected reference delta. '
          'Do not propagate raw provider diagnostics.'),
    322: ('Media qualification',
          'Compare invalid image outcomes by stable category independently of provider text.'),
    329: ('Compatibility recipe importer',
          'Include the v11.7.0 excess argument rejection. Test absent, false, textual false and empty defaults independently.'),
    332: ('Magic one-step suggestions',
          'Keep deterministic input analysis local and distinct from optional AI guidance. Never relay '
          'detected inputs, suggested arguments or match details to an assistant.'),
    336: ('End-to-end reference recipes',
          'Reconcile the 2,257 captured recipe declarations, including 485 multi-step cases, and cover operations '
          'without a static recipe fixture using independently licensed examples.'),
    337: ('Feature-complete parity candidate',
          'Reconcile the five v0.15.0 coverage matrices, including 506 distinct operations and 1,294 argument '
          'declarations. Account for all differences and separately reviewed additions.'),
    341: ('Provider replacement tests',
          'Test changing providers without changing wire identity. Unsupported required suites must fail '
          'closed before output or private material leaves the owning adapter.'),
    348: ('HTTP server replacement seam',
          'Recheck the documented Web API against both adapters using the website and an independent client.'),
    350: ('TLS replacement seam',
          'Require equivalent group enforcement, peer authentication, key updates and resumption policy '
          'from every replacement, including a future Brynja adapter.'),
    365: ('Backup and disaster recovery',
          'Inventory protected and historical plaintext exports, keys and retention. Restore under the '
          'current policy and exercise key migration without re-enabling a retired write suite.'),
    367: ('Distribution assessment and provenance binding',
          'Bind signer role, suite, key epoch and threshold to each signed asset. Test revocation and '
          'manifest substitution before adding the independent dual-signature proof.'),
    386: ('Scope freeze',
          'Freeze an explicit support matrix for transport, authentication, archives, signing and optional '
          'help. An unqualified profile remains disabled. No blanket quantum-proof claim.'),
    392: ('API and authorization assessment',
          'Audit every public Web API operation and assert that website-only routes cannot bypass the published contract.'),
    393: ('Data and cache assessment',
          'Verify that model prompts, outputs, sensitive traces and recovery material never enter '
          'persistence, analytics, search or caches without an explicitly qualified policy.'),
    396: ('Supply-chain release proof',
          'Repeat independent manifest verification, signer withdrawal and rollback checks on exact '
          'release bytes. Include all admitted optional packs and their licenses.'),
    400: ('GA acceptance decision',
          'Require the signed profile matrix, residual classical exposure and migration deadlines. Confirm '
          'the no-model experience and all enabled model evidence, or remove unsupported model artifacts.'),
}
