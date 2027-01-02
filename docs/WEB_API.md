# Web API and client contract

The website is a client of Runasmidja. Every hosted use case must be
available to an independent client through the same documented, versioned
Web API. A user should be able to automate a supported task with a normal
HTTP library, without scraping a page, simulating clicks, or installing
Runasmidja's reference containers.

## Which path runs a request?

| Choice | Client path | Data boundary |
| --- | --- | --- |
| Local website | Page → local client → Dedicated Worker → Wasm → Rust engine | Stays in the browser. The page has no API connection, account or persistence |
| Native tool | Native client → Rust engine | Process memory and caller-selected input/output |
| Hosted website, explicit remote | Separate site → documented Web API → application services | Deliberate disclosure, authenticated authority, quotas and retention |
| Third-party client | Same documented Web API → same services | Same authorization, error categories, limits and object ownership |

The two local clients share the [linear recipe runner](api/linear.md)
and the [seed decoder](releases/v0.14.0-scope.md). The last two are
planned. The health probe and the static demo server accept no transform
requests. The browser worker envelope is private to the client.

## Try the shared client

At v0.16.0 the [Rust interface](../crates/runasmidja-application/src/lib.rs)
is used in both the CLI and the worker. See [v1 messages](api/README.md)
and [complete fixture values](api/examples-v1.json). Run
`python3 scripts/check_client.py` to compile an independent consumer and
compare its behavior with the JSON examples. This command makes no HTTP
requests. The first HTTP transport and OpenAPI document remain v0.29.0 work.

At v0.20.0 both clients can search installed operations offline. The
[saved-metadata contract](api/README.md#search) has [independent examples](api/search-v1.json).
It accepts the same bounded query for either deployment. Authority comes
from a verified session and current object permissions. The hosted
transport and provider adapters remain planned.

## Design rules

1. **Start with a use case.** Define the command, typed inputs, required
   capabilities, limits, safe errors and expected results before connecting
   a UI. Keep Rust domain types independent of the protocol and framework.
   Match the semantics of corresponding local and remote commands. A
   missing capability stays unavailable. Local data never falls back to
   the server.
2. **Publish the hosted contract.** Keep a machine-readable
   [OpenAPI description](https://spec.openapis.org/oas/latest.html)
   under version control from the first HTTP adapter. Each public operation
   has a stable operation ID, method and path, documented authorization,
   limits, status codes, media types and working examples. Provide a
   readable guide and a minimal command-line example that ordinary clients
   can reproduce. No private UI-only execution or persistence routes.
3. **Keep the wire predictable.** Version the HTTP API independently of
   application releases, recipes and operation revisions. Use decimal
   strings for large unsigned positions and lengths that cross JSON.
   Reject duplicate keys, unknown required features and invalid types.
   Specify binary transfer and pagination. Report safe problem categories
   using [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) without embedding
   input, credentials, raw provider errors or internal paths.
4. **Protect every caller.** Authenticate the actual principal and recheck
   object authority on every access. Website sessions need browser-specific
   CSRF, origin and cookie protections. Independent clients need scoped,
   revocable credentials. Never issue a privileged service key to a page.
   Bound uploads, retries, queues, work, observation and retention. Keep
   command retries idempotent where specified and terminal results stable.
   Preserve the separate [browser origins](BROWSER_SECURITY_PROFILES.md).
5. **Prove compatibility.** Run shared success, limit, error, denial,
   cancellation and large-offset vectors on every applicable client.
   Compare documented and implemented routes in both directions. Require
   a reviewed compatibility decision for every schema change. Breaking
   changes need migration examples and an explicit support window before
   retiring the old version. Use the same tests when replacing HTTP
   libraries with Vef or adopting a different service provider.

## Delivery sequence

| Owner | Required evidence |
| --- | --- |
| v0.16.0 | Portable commands, versioned envelopes, positive and negative serialized fixtures, independent client |
| v0.20.0 | Offline lookup, portable metadata requests, authority checks and both backend contract fixtures |
| v0.23.0–v0.28.0 | One operation catalogue, validation and local worker client. Page has no provider dependencies |
| v0.29.0 | First loopback OpenAPI subset and an executable HTTP example. Local/HTTP parity. No public remote route |
| v0.41.0 | Fresh clone rehearses the API guide and website on synthetic data without a database |
| v0.103.0–v0.105.0 | Expand the specification, compare schemas, document job lifecycles, bounded binary transfer and recovery |
| v0.133.0 | Qualify the explicit remote website and independent client with shared access-denial and isolation evidence |
| v0.348.0 | Run the same HTTP contract with a replacement adapter |
| v0.392.0 and 1.0 | Independent assessment, complete route coverage, compatible clients and migration guidance |

Generating a specification alone does not qualify behavior. Until the
remote security gates pass, HTTP execution remains private to integration
tests. The local website remains useful on its own.
