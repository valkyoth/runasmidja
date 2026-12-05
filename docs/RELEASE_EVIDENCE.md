# Reviewing release evidence

From v0.10.0, the versioned TOML scope fixes the baseline tag and commit, assessor
and reviewer account names, target-to-command mapping and required CycloneDX
inventory paths. One maintainer may hold both roles. Review this scope in the
candidate diff against the previous signed tag. The version must match the
workspace. Historical releases use their tagged checker and historical format.
[First scope](releases/v0.10.0-scope.toml)

## Candidate

On the clean, committed candidate run

```sh
python3 scripts/check_release.py --describe 0.10.0
python3 -m unittest discover -s scripts -p 'test_release*.py'
```

The first command prints the commit, source digest and each required inventory's
SHA-256 in a copyable, pending TOML record. Fill in the observed results after review. The source digest is SHA-256 of Git's raw root tree object content.
That tree recursively binds tracked names, permissions and blob identities,
including the candidate's pending assessment. The inventory digests cover the
raw committed file bytes. Both commands can be run without credentials.

## Maintainer acceptance

Review the exact candidate, the actual target results, severity dispositions
and any limitations. Record findings, commands, results, remediation, retest
and limitations in the existing Markdown report. Include one status, reviewed
commit, source SHA256 and unresolved count for each of critical, high, medium
and low. Critical and high counts must be zero within the approved scope.
Describe accepted risks, impact and ownership explicitly.

Put the status, hashes and severity counts before the first section. End the report with a single fenced TOML block after reviewing the evidence. Keep other sections in plain Markdown. Use the
following fields. Only the maintainer's affirmative decision supports PASS.

| Field | Required contents |
| --- | --- |
| schema | Integer 1 |
| assessor, reviewer | Exact account names from the reviewed scope |
| decision | `accept-scoped-source` |
| disposition | A short account of the findings and their resolution or acceptance |
| targets | Table with every scope target as a key and a string starting with `PASS: ` followed by the concrete observed result |
| artifacts | Table mapping every quoted scope path to its SHA-256 from the reviewed candidate |

Commit only the permanent report as a direct, single-parent child of the
candidate. Run `python3 scripts/check_release.py 0.10.0` on that clean commit.
Changing a mode, source file, scope or target requires rechecking the affected
evidence. The new review must identify the new candidate.

## Limits and authority

The checker reads tracked regular blobs from Git. Report and notes are limited
to 64 KiB each, scope to 16 KiB, the root tree to 1 MiB and each inventory to
16 MiB. A scope may name 1–32 targets and 1–32 inventories. Human observations
are bounded to 512 printable characters. Keep private logs out of the report.

A person who can edit the candidate can also change the scope or write a
plausible false report. Identity fields record the claimed participants. The
maintainer verifies who performed the review, checks the results and retains
authority over signing the release tag. A matching inventory digest establishes
which bytes the reviewer referenced. Authenticating the built binary, its
builder and the assessment against independent trust roots belongs to v0.367.0
before distribution. The metadata command has no publishing capability.
