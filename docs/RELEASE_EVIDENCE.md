# Reviewing release evidence

From v0.10.0, the versioned TOML scope fixes the baseline tag and commit, assessor
and reviewer account names, target-to-command mapping and required CycloneDX
inventory paths. One maintainer may hold both roles. Review this scope in the
candidate diff against the previous signed tag. The version must match the
workspace. Historical releases use their tagged checker and historical format.
See the [initial scope](releases/v0.10.0-scope.toml) and the [current scope](releases/v0.10.1-scope.toml).

## Candidate

On the clean, committed candidate run

```sh
python3 scripts/check_release.py --describe 0.10.1
python3 -m unittest discover -s scripts -p 'test_release*.py'
```

The first command prints the commit, source digest and each required inventory's
SHA-256 in a copyable, pending TOML record. Fill in the observed results after review. The source digest directly covers every committed leaf, including the candidate's pending
assessment. SHA-256 starts with the ASCII bytes of `runasmidja-source-tree-v1`
and a NUL byte. In raw pathname byte order, append the ASCII Git mode, full
raw path and raw blob contents. Prefix each field with its byte length as an
unsigned 64-bit big-endian integer. Symlinks contribute their stored target
bytes. Gitlinks are rejected. The inventory digests cover the
raw committed file bytes. The checker bounds Git output, inventory size and
aggregate bytes. It parses the required artifacts as unambiguous UTF-8
CycloneDX and checks image service names before hashing. Neither identity nor
structure proves current scanner results. Compare the exact snapshots and
check provenance separately. Both commands can be run without credentials.

## Maintainer acceptance

Review the exact candidate, the actual target results, severity dispositions
and any limitations. Record findings, commands, results, remediation, retest
and limitations in the existing Markdown report. Include one status, reviewed
commit, source SHA256 and unresolved count for each of critical, high, medium
and low. Critical and high counts must be zero within the approved scope.
Describe accepted risks, impact and ownership explicitly.

Put the status, hashes and severity counts before the first section. End the
report with a single fenced TOML block after reviewing the evidence. Use
unique level-two headings and plain Markdown for the required sections.
The narrative forbids extra fences, raw less-than signs and both HTML
comment endings. Write `&lt;` for a comparison, and use named Markdown links.
These are report formatting checks. They do not sanitize arbitrary Markdown
for use on a website. Use the following fields. Only the maintainer's affirmative decision supports PASS.

| Field | Required contents |
| --- | --- |
| schema | Integer 1 |
| assessor, reviewer | Exact account names from the reviewed scope |
| decision | `accept-scoped-source` |
| disposition | A short account of the findings and their resolution or acceptance |
| targets | Table with every scope target as a key and a string starting with `PASS: ` followed by the concrete observed result |
| artifacts | Table mapping every quoted scope path to its SHA-256 from the reviewed candidate |

Commit only the permanent report as a direct, single-parent child of the
candidate. Run `python3 scripts/check_release.py 0.10.1` on that clean commit.
Changing a mode, source file, scope or target requires rechecking the affected
evidence. The new review must identify the new candidate.

## Limits and authority

The checker reads tracked regular blobs from Git. Report and notes are limited
to 64 KiB each, scope to 16 KiB and each inventory to 16 MiB. Source hashing admits up to
20,000 leaves, a 4 MiB Git listing, 16 MiB per blob and 512 MiB total blob
content, with a 120-second aggregate deadline. A scope may name 1–32 targets and 1–32 inventories. Human observations
are bounded to 512 printable characters. Keep private logs out of the report.

A person who can edit the candidate can also change the scope or write a
plausible false report. Identity fields record the claimed participants. The
maintainer verifies who performed the review, checks the results and retains
authority over signing the release tag. A matching inventory digest establishes
which bytes the reviewer referenced. Authenticating the built binary, its
builder and the assessment against independent trust roots belongs to v0.367.0
before distribution. The metadata command has no publishing capability.
