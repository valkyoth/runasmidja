# Fluxheim loopback exercise

Run `python3 scripts/qualify_fluxheim.py` on Linux/amd64 with rootless local
Podman, the Rust musl target, Python 3, nsenter and setpriv. No login,
signing key, local Fluxheim source checkout or full service stack is needed.
The command uses the local engine, clears remote engine overrides in its
process and never publishes a port. Use the other documented direct probe
checks on systems without user namespaces. This fixture is optional.

The [proxy](health.toml) runs as a nonroot user with no capabilities and
no external interface. A capability-free client runs as mapped UID 65532
inside the same network namespace. A native process and then an owned
scratch container supply the fixed probe on loopback. The script tests
GET success, unrelated route and method denial, forwarded identity removal
against an observing synthetic backend, an actual read timeout, no cached
success during an outage, and backend and proxy restart. Both legs are
plaintext HTTP/1.1. No listener authenticates or terminates TLS. Later TLS
evidence must come from the client, proxy and server at their actual hops.

## Development evidence on 2027-01-01

The [lock](image.lock.json) selects the official [v1.8.3](https://github.com/valkyoth/fluxheim/releases/tag/v1.8.3)
proxy-wolfi amd64 manifest. The maintainer-signed source tag resolves to
`14d7b6cfc9b16c39a8dc0d4770f59290c8feea48`. The signed workflow revision
`0e5205f511c18f03749c9e52f1d1a0baefa64ca1` produced
[run 52314890353](https://github.com/valkyoth/fluxheim/actions/runs/52314890353).
The GitHub artifact `tested-1-proxy-wolfi` (ID 18058961092, SHA-256
`e039af572ec3c6efaa6a4a8b800567a1113f0e8fa625aafc92cc4a386e6c73b5`)
contained exactly the pinned digest. All eleven uncompressed base layer
IDs matched the recorded Wolfi base. These observations rely on GitHub
and the publisher. The artifact expires. No image Cosign signature was
found. Image authentication for deployment is pending.

The [Trivy report](../../../sbom/images/fluxheim.cdx.json) covers 26
components with zero blocking findings. It omits the Rust executable.
A separate RustSec review of the upstream v1.8.3 lock found 38 advisories
across the entire workspace. The Linux musl normal dependency graph with
`profile-proxy-edge,acme-client` includes crypto-bigint 0.7.5, ctutils
0.4.3 and serde_json 1.0.154 with advisories RUSTSEC-2026-0387, -0385,
-0649, -0650 and -0659. The graph alone does not establish runtime
reachability. This is a private synthetic integration test only. Keep
untrusted traffic and production credentials away. Reassess the exact
proxy build before any deployment at v0.129.0.
