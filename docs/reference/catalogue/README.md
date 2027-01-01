# CyberChef compatibility baseline

Runasmidja tracks functional gaps independently of upstream releases. These
are reference records. **Zero parity credit** follows from extraction.
The local strict decoder already runs on both targets but differs from the
reference's automatic delimiter selection.

| Capture | Source | Operations | Category entries | Arguments | Recipe declarations | Operations named in recipes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Historical | [v11.5.0](https://github.com/gchq/CyberChef/tree/8cd426dd4f40f1423912d5fad91b578a86a65112) | 505 | 539 | 1,294 | 2,239 | 354 |
| Selected | [v11.7.0](https://github.com/gchq/CyberChef/tree/2380912b8dc8bff57db7bee5826f03ce1ea9cbba) | 506 | 540 | 1,294 | 2,257 | 355 |

The [capture ledger](captures.json) records annotated tag objects, peeled
commits, archive hashes, 17 categories including empty Favourites, type
counts and 19 changed inventory files. GitHub reported valid tag signatures
on 2027-01-01. The local verifier checks the pinned bytes. Independent
signer trust and any future update require separate review. The per-tag
`.sha256` files cover source, operation/browser/Node test and helper files,
package metadata, changelog and license. Other archive files have only the
whole-archive binding.

## Reading the five matrices

1. **Operations.** [A–K](operations-a-k.json) and [L–Z](operations-l-z.json)
   key each registry source by `cc.` plus its case-sensitive file stem.
   This stable tracking key is independent of the product operation ID.
   The display name is the recipe token. The Node alias follows the upstream
   [naming rule](https://github.com/gchq/CyberChef/blob/2380912b8dc8bff57db7bee5826f03ce1ea9cbba/src/node/apiUtils.mjs).
   Search synonyms and category duplicates confer no extra capability.
   The index generator enumerates operation modules. We parsed every
   exported operation constructor without executing one. All names match
   the category set. A test-only upstream operation remains in the count.
2. **Arguments and semantics.** Identity is operation plus zero-based
   position, even for an unnamed argument. Keep declared types, raw
   order, group labels, toggles, conditional visibility, ranges and
   explicit indices. A selection records the declared choice after
   excluding bracketed headings. Editable preset labels carry fingerprints
   of the source data. A preset control is an action, not an ordinary default.
   Missing defaults remain absent. In particular PEM to JWK leaves a
   boolean unspecified, and Unicode Text Format declares two strings
   in boolean fields. Missing, empty and false need independent fixtures.
   Preserve input, underlying output and any presentation type separately.
   Manual execution and flow-control flags are source declarations.
   v0.23.0 owns explicit product descriptors, safe errors and revisions.
3. **Recipes.** [Recipe index](recipes.json) records source suite, UTF-16
   position and ordered tracking keys including repeats. There are 2,938
   steps and 485 multi-step declarations. These are locations in 203
   operation test modules, not a count of passed or unique recipes.
   Ten named recipe references in the bundle tests resolve to their static
   definition. The 151 operations without a declaration need independent
   fixtures. Even a named operation may lack negative or boundary cases.
   v0.336.0 owns independent execution and recipe-level comparison.
4. **Workbench.** [Feature index](workbench.json) assigns 27 user-facing
   tasks to an evidence source and a delivery owner. These manually
   reviewed groups do not claim exhaustive UI coverage. v0.102.0 and
   v0.388.0 qualify accessibility and workflows.
5. **Targets.** Each row requires browser-local and native evidence
   (1,012 pairs). Ten Node exclusions are recorded separately. A callable
   upstream export, a server workaround or compilation is insufficient.
   Future execution, eligibility, limits, authorization, sensitivity,
   provider versions, error behavior and differences must be reviewed
   before v0.337.0 can close a gap. Do not edit the historical capture
   to grant credit.

## Decisions for the selected revision

- Adopt the bundle parser as a display requirement at v0.266.0. Preserve
  certificate order and bounded indexed diagnostics. Never infer chain
  trust, revocation status or authorization from successful parsing.
- Adopt bounded byte offsets for malformed Protobuf at v0.293.0. Preserve
  the diagnostic position without arbitrary provider text. The 505 shared
  operation configurations, including argument defaults, compare equal.
  The Protobuf implementation changed even though its signature did not.
- v0.329.0 must reject excess arguments when importing recipes. Include
  the updated Hex negative case and test defaults separately from explicit
  empty values. v0.322.0 tests invalid image diagnostics semantically.
- v0.98.0 handles mixed dragged items with absent file entries. Status
  markup and packaging updates remain implementation choices. Never
  import untrusted HTML or vendor UI code for compatibility.

[Prior operation exceptions](prior-operations.json) and
[prior suite exceptions](prior-recipes.json) restore the historical
records after dropping the added operation and suite. Future monitored
releases go into a separately reviewed delta. A freshness check cannot
admit any new behavior.

## Reproduce

Run `python3 scripts/check_reference.py` offline to verify the committed
capture, its checksums and relationships. For an independent regeneration
use Node 22+, npm and Python 3. Use a trusted checkout.

```sh
python3 scripts/capture_reference.py --check --fetch --install-parser
node tests/web/reference.proof.mjs
```

Subsequent checks can omit both setup flags. Exact archives and the
isolated hash-pinned MIT Acorn parser stay under ignored `.local`.
`--write` is an explicit maintainer operation. A changed archive hash
requires review even if upstream repacked the same commit.

Static analysis supports the observed literal, imported table, option,
file-signature and named-recipe shapes. No evaluator, upstream installation
or arbitrary expression fallback is used. Runtime language and timezone
options retain a source reference alongside the known initial selection.
Hints, large values, credential-like examples and selected preset data
are represented by hashes. A reference with `start` and `end` binds UTF-16
source positions and SHA-256 of that UTF-8 encoded source slice. Preset
fingerprints use sorted compact UTF-8 JSON. UI coercion, host-specific
choices, detected effects, conversions and error behavior still need
runtime evidence. This inventory does not enable any provider.

## Attribution

Factual metadata derived and reformatted from GCHQ CyberChef, Crown
Copyright 2016 and subsequent contributors as credited in the linked
sources. The snapshots declare Apache-2.0 and include the same
[Apache license](LICENSE-APACHE-2.0). Runasmidja's own code is EUPL-1.2.
No upstream test inputs, implementation modules, binaries or trained
models are distributed here. Review each fixture, data source, model and
provider license independently before reuse.
