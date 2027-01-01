# Maintainer trust inventory

Reviewed for v0.12.0 on 2027-01-01. The maintainer owns all rows until
deployment roles exist. Keep this inventory free of private paths, key
material, credential values and user data. The [migration plan](POST_QUANTUM.md)
assigns future owners. No post-quantum profile is qualified.

| Purpose and trust root | Current lifetime and boundary | Review and recovery |
| --- | --- | --- |
| Source and release history | SSH Ed25519 against locally trusted maintainer signers. SHA-256 binds committed bytes and inventories for the review lifetime | Check the known signer for releases. Replace a lost key through independent owner verification before trusting a successor. Keep the old verification history |
| Rust compiler and public packages | rustup distribution trust and HTTPS, Cargo registry checksums and lockfile, PyPI wheel and tool archive hashes. Public artifacts persist in local caches | Check the [pins](upstream-lock.json) and RustSec, inspect new build scripts and features, repeat isolated build and portable graphs. Rebuild from clean caches on compromise |
| GitHub Actions | Reviewed action commit, repository SHA policy, ephemeral read-only checkout. No deployment grants. Current OIDC issuer metadata uses HTTPS | Check both release tag and peeled commit. Reject ref movement. Recheck live settings before release. Authenticate a real private workload before enabling it |
| Reference images and tools | Registry TLS and reviewed immutable digests. Selected Sigstore publisher/issuer identities in the [policy](../deploy/podman/image-policy.json). Local builders and archives trust the account and host | Compare indexes and actual platform leaves. Retain supplier notices. Replace compromised artifacts and retest receipts. The [proxy smoke](../deploy/podman/fluxheim/README.md) has narrower evidence |
| Test vault | Self-signed RSA-3072 test certificate, 30 days, private trust anchor and SAN with TLS 1.3. New fixtures use a server-only leaf from v0.17.0. Login-session recovery. KV v2 fixed version 1. Service tokens at most 900 seconds, work grants at most 15 seconds | Fail on missing trust. Revoke and stop on compromise. Provision a separate disposable instance on expiry. No unattended reuse of lost custody |
| Signing test | Local RS256 test issuer, Ed25519 Transit signer and in-vault fixture keys for the isolated instance. No project release authority | Recheck roles, purpose, expiry, revocation and reacquisition through the [local exercise](../README.md#reproduce-the-build-and-release-credential-tests) |
| Plaintext test traffic | Disposable PostgreSQL, Valkey and HTTP probes. No transport guarantees, use only synthetic fixtures | Keep loopback-only. v0.130.0 must qualify every production connection and trust root before deployment |

## Application identities at v0.16.0

| Principal | Present state | Trust decision still required |
| --- | --- | --- |
| Local visitor | No login. The UI controls a single-use local approval and immutable request input | A run ID, generation, recipe or artifact name never proves who the user is. No authority crosses to a remote service |
| Hosted account and API client | Absent | Authenticate issuer, audience, session or token lifetime and scope independently of operation or key versions. Recheck resource ownership on each call |
| Service and worker | Development AppRoles for fixture duties only | Verify workload identity, CA, service name and optional client certificate at each hop. Production client issuance, revocation and trust updates remain open |
| Build and release workload | Synthetic local issuer and short-lived grant tests | Rehearse a real GitHub assertion at the first connected publisher. A local demo approval cannot request a vault grant |
| Operator and recovery | Disposable bootstrap and recovery custody | Independent production recovery, key rotation and rollback policy are unqualified |

The model reserves distinct identifiers for suite, parameter, purpose, key
and policy revisions. It interprets none as credentials, provider capability,
cryptographic strength or permission to roll back. The
[transition plan](POST_QUANTUM.md) owns provider and identity qualification.

## Recurring review

The weekly [workflow](../.github/workflows/freshness.yml) checks published
versions and digests. It never deploys changes. Before updating a dependency
and on each review, check relevant [RustSec advisories](https://rustsec.org/advisories/),
[OpenBao advisories](https://github.com/openbao/openbao/security/advisories),
[Valkey advisories](https://github.com/valkey-io/valkey/security/advisories),
[PostgreSQL security](https://www.postgresql.org/support/security/19/),
[Fluxheim releases](https://github.com/valkyoth/fluxheim/releases) and
[Meilisearch releases](https://github.com/meilisearch/meilisearch/releases).
Review vendor withdrawal notices and relevant standards errata including
[NIST FIPS 203](https://csrc.nist.gov/pubs/fips/203/final),
[FIPS 204](https://csrc.nist.gov/pubs/fips/204/final) and
[TLS](https://www.rfc-editor.org/errata_search.php?rfc=8446) manually.
These checks require judgment. No automatic feed proves an implementation safe.

Record changed pins, scope, known risks, compensating controls and the
next review trigger in release notes. For an unavailable source, retry
without substituting mirrors or updating trust automatically. For a new
finding, assess reachability and impact separately from whether an update
exists. Decide containment or replacement according to actual exposure.
A freshness failure never changes a running deployment. Users with their
own infrastructure retain their [operator choices](CONTAINER_DEPLOYMENT_PLAN.md).
