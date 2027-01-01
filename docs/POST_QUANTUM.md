# Post-quantum migration and evidence

**Planned.** The current fixture uses a classical RSA development certificate,
a synthetic RS256 identity and an Ed25519 test signer. PostgreSQL and Valkey
fixture traffic is local and plaintext. No product cryptography or negotiated
post-quantum protection has been qualified. There is no general
“quantum-proof” guarantee.

The first priority is confidentiality for data that must remain private for a
long time. Keep payloads off the network by default. Assess the lifetime of
stored private projects, exports, keys and backups before introducing a
service that can retain them. Later key rotation cannot retrieve copies that
someone already collected. Track long-lived signature roots separately.

See the [maintainer inventory](TRUST_INVENTORY.md) for v0.12.0 trust
anchors, lifetimes and review triggers.

## Starting inventory for v0.10.1

This snapshot records observable mechanisms in the development scope. Each
next owner must revisit its row when choosing a provider or deployment.
An unknown or unmeasured property cannot satisfy a required profile.

| Trust boundary | Current evidence | Next owner |
| --- | --- | --- |
| Source and release | ED25519 signature on the v0.10.0 Git tag, SHA-256 source and inventory digests. Digests alone give no signer identity | v0.12 records verifier roots and upgrade paths. v0.378 qualifies the distribution policy |
| Upstream inputs | Cosign verification on selected indexes and tools, pinned hashes for other inputs, trusted local image assembly. No post-quantum provenance claim | v0.12 inventories supplier trust and replacement paths, v0.396 checks release inputs |
| Local vault | TLS 1.3, explicit private anchor and a self-signed RSA-3072 development certificate. The negotiated group is unrecorded | v0.17 defines the client boundary, v0.375 qualifies negotiated transport |
| Build identities | Local RSA-2048 issuer and RS256 test assertions, Ed25519 Transit test signatures. Real GitHub exchange remains unqualified | v0.16 assigns role IDs. Qualify the issuer before the first private job and recheck at v0.376 |
| PostgreSQL and Valkey | Private plaintext fixture connections. Loopback probe traffic also has no transport protection | v0.11 records proxy hops, v0.130 owns production TLS |
| Stored user data and model packs | No such data or packs ship. No migration or distribution evidence exists | v0.18–0.19 define data protection, v0.30 defines pack trust, v0.377–0.378 qualify both |

## What an operator can claim

Keep one small inventory in the release evidence. Each row has an owner,
purpose, peer or object family, data lifetime, suite and encoding, provider
and version, key custody, trust anchor, minimum policy epoch, tested target,
result, evidence reference, review date and replacement plan. Record public
identifiers only. Include dependencies and external services. Use
[CSWP 39](https://csrc.nist.gov/pubs/cswp/39/considerations-for-achieving-cryptographic-agility/final)
as a migration checklist. Recheck standards, errata and provider support before
admission and on the regular upstream review.

| Boundary | Early decision | Evidence required before a claim |
| --- | --- | --- |
| Browser, Fluxheim, direct server, outbound clients | v0.11, v0.130, v0.133 and v0.350 separate each TLS termination | v0.375 records negotiated key establishment on every applicable leg including resumption |
| Service clients | v0.17, v0.108 and v0.130 cover OpenBao, PostgreSQL, Valkey and optional Meilisearch | v0.375–0.376 prove both transport and peer identity on the deployed versions |
| User and workload identities | v0.16 and v0.131 inventory issuers, OIDC, client certificates, access tokens and bootstrap trust | v0.376 records issuer, signature, chain and revocation support independently |
| Secrets, artifacts, backups and exports | v0.18–0.19 and v0.365 bind purposes and versioned envelopes | v0.377 demonstrates safe read migration, new-write policy, restore and retirement |
| Applications, workers, packs, plugins, models and updates | v0.30, v0.101, v0.345 and v0.366–0.367 define manifest and root policy | v0.378 and v0.396 require independent verification and signer recovery on the actual distribution |
| Workbench operations | v0.35, v0.173, v0.208 and v0.286 separate compatibility analysis from service trust | v0.373–0.374 establish provider evidence per role. No automatic enablement of new operations |

For example, a browser connection with hybrid key exchange, a classical
certificate and a classical proxy-to-server hop earns **hybrid key exchange
on the browser hop only**. Never infer a property from a product name, an
advertised group list, TLS 1.3 alone, a proxy request header or a build flag.
The TLS endpoint must supply trustworthy negotiated evidence. A browser page
cannot enforce an arbitrary handshake policy. Enforce it at the controlled
server or proxy, or declare the profile unavailable.

## Policy and implementation order

1. **Inventory first.** v0.12 starts the inventory. v0.16 defines portable IDs
   for purpose, suite, parameter set, encoding revision, key version and
   policy epoch. v0.372 reconciles it with actual deployments. Use
   `runasmidja-crypto` for policy contracts, with separate audited adapters.
   A future Brynja provider must satisfy the same tests. Portable public
   contracts remain independent of provider types and host allocation.
2. **Use reviewed standards.** v0.373 first qualifies ML-KEM-768 for key
   establishment through a maintained implementation of
   [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final) following
   [SP 800-227](https://csrc.nist.gov/pubs/sp/800/227/final). v0.374 qualifies
   one [ML-DSA](https://csrc.nist.gov/pubs/fips/204/final) signing profile.
   Pin key formats, context, sizes and verification rules in each scope.
   [SLH-DSA](https://csrc.nist.gov/pubs/fips/205/final) is a possible distinct
   offline trust option. It needs a separately numbered provider pass before
   use. Never switch algorithms on verification failure.
3. **Protect each connection.** For TLS 1.3, try the standardized
   X25519MLKEM768 group through a maintained TLS stack following
   [RFC 10024](https://datatracker.ietf.org/doc/html/rfc10024).
   Verify certificate identity, trust, usages and expiry independently.
   Use [RFC 9881](https://datatracker.ietf.org/doc/html/rfc9881) when
   admitting ML-DSA X.509 identifiers. Protocol, certificate and trust-store
   support each need evidence. Reject early data for sensitive requests.
   Force a new qualifying handshake when a ticket cannot demonstrate the
   current minimum or crosses a trust-policy change.
4. **Separate signing roles.** Keep project-controlled key custody under
   [OpenBao policy](SECRETS_POLICY.md). Use approved nonexportable signing
   services only where the actual provider supports the required algorithm.
   Preserve explicit external identity and recovery trust assumptions.
   A provider gap leaves that role unavailable. Never implement a primitive,
   hybrid combiner, private key store or protocol to work around it.
5. **Account for cost.** Before enabling a provider, pin exact maximum
   message, key, certificate chain and signature lengths, peak memory,
   handshake concurrency, verification work, timeouts and artifact growth.
   Cover constrained browsers, Wasm, native clients, proxy limits and
   server admission. Test one below, at and above each limit and reject
   malformed encodings before expensive work. Record interoperability,
   independent standardized vectors, secret disposal and failure evidence.

A deployment chooses a minimum for each purpose from a locally reviewed
policy. The **compatibility** profile documents any classical-only paths,
their exposure, owner, review date and migration trigger. The **required**
profile refuses to send credentials or accept an object until every required
property has been demonstrated. A remote peer, incoming recipe or older
manifest can never lower a minimum. An optional provider failure leaves
ordinary unrelated operations available.

## Transition drills

- **Stored data.** Authenticate the object identity, suite, version, purpose
  and key reference as part of a reviewed envelope format. Authorize reads
  independently. Permit bounded old reads during migration and forbid old
  writes. Rewrap only if confidentiality of the underlying data key remains
  established. Otherwise issue a fresh key and re-encrypt authenticated data.
  Track historical backups, snapshots, caches and exports until retired.
  Test interruption, mixed-version reads, replay, revoked keys, staged
  authentication failure, restore and resumption. Never publish unauthenticated
  plaintext or declare old copies protected retroactively.
- **Signed releases.** Distribute a trusted verifier and root policy outside
  the origin being verified. Use the same canonical manifest bytes for both
  independent signatures. Bind product, version, channel, target, artifact
  digests, roles, expiration and monotonically increasing policy epoch.
  Require both signatures under the dual policy. Pin its minimum outside the
  downloaded manifest. Reject one missing signature, incompatible roots,
  mixed releases, revoked keys, stale manifests and manifests from another
  target. For a disconnected first install, require an independently obtained
  minimum and time or freshness evidence. Exercise root loss and replacement.
- **Rollback.** Allow a previous application binary only if still trusted and
  able to read current data under the current policy. Never restore an older
  minimum by restoring an old database. If the required service is missing,
  fail that protected operation, show a safe remedy and test recovery.

The [O2 handoffs](releases/phase-o2.md) own migration evidence. v0.385 repeats
operational recovery, v0.386 freezes the matrix and v0.400 reviews the exact
candidate. Include what remains classical, who accepts it and when it must
be revisited. A passing compatibility profile cannot authorize a stronger
deployment label. Product parity, signature verification, formal provider
validation and suitability for any regulated use are separate decisions.
