# Release Runbook

## Development checkpoints

From v0.11.0 work through one bounded version at a time. First freeze its
scope, tests and expected limits. Run the common gate and the relevant
runtime and failure checks. Fix regressions before recording the version as
one local commit with implementation, tests, inventory and release notes.
Continue directly to the next pass. Skip separate pentest stops and report
commits during this development loop. Never infer a PASS or publish a tag.

At a break, collect `git log --reverse --oneline v0.10.0..HEAD` and
`python3 scripts/check_release.py --describe X.Y.Z` on a clean checkout.
The scope points to the last signed release for cumulative coverage.
Use `git show <commit>` for a single checkpoint. Record the range actually
tested and any limitations, including skipped optional hosts. Keep local
scratch reports out of Git. A review of earlier checkpoints cannot attest
later code.

## When the maintainer selects a release

The following procedure applies to an actual release candidate or tag.
The maintainer performs the pentest and decides acceptance.

1. Capture exact bounded scope, public behavior, numeric limits and test IDs.
2. Implement one pass and run common and release-specific gates, including real
   services/browsers/providers where claimed; refresh dependency/tool metadata.
3. Update threat controls, parity matrices, limitations, CHANGELOG and notes.
4. Stop implementation and say the candidate is ready for the maintainer's
   pentest. Commit completed candidate work locally as needed, without implying
   pentest acceptance. Record the exact source digest, candidate commit and test
   results so the tested source can be matched to the accepted assessment.
5. If the pentest finds issues, read the maintainer's local PENTEST.md, fix them,
   run affected tests and document remediation. Hand the candidate back for
   retest; repeat until the maintainer confirms green. Never infer pentest PASS
   from automated tests or from fixes being complete.
6. After green, commit the tested source locally and preserve the maintainer's
   assessment in a permanent report with reviewed commit, unchanged source
   digest, commands, findings/resolutions, retest and limitations. The existing
   checker requires a report-only direct child commit; prepare both local
   commits as bookkeeping for one maintainer push, without another approval step.
   Remove private scratch only after its reviewed findings are preserved.
7. The maintainer pushes the commits. Wait for the required GitHub checks,
   including CodeQL Default. If GitHub fails, use the reported failure to fix
   the candidate, rerun local checks and update the pentest report honestly.
   Changes affecting tested behavior require maintainer retest before restoring
   PASS; unchanged coverage can retain its evidence. After green, commit locally
   again, let the maintainer push, and repeat until GitHub is green.
   For v0.3.0 onward, run `python3 scripts/check_github_policy.py` locally before
   release to verify live platform SHA enforcement; do not put administrator
   credentials in CI. See [workflow bootstrap boundary](WORKFLOW_POLICY.md#platform-bootstrap-boundary--sast-001-remediation).
8. Stop and wait for the maintainer to explicitly request the version tag.
   Only then check readiness, create the signed tag and push that version tag.
   Tag authorization does not implicitly authorize publishing distributions.
   Keep hashes/notices/SBOM with separately approved distributions.

This release procedure does not pause ordinary checkpoint development.
Local commits do not authorize pushing or tagging.

From v0.10.0 the [evidence procedure](RELEASE_EVIDENCE.md) fixes the scoped
participants, target checks and inventory hashes. Use `--describe` on the
candidate. Run the normal checker on its report-only child. The maintainer
authenticates the assessment and separately authorizes signing.

Apply [G0–G7](VERIFICATION_GATES.md). The trust-contract and distribution-binding
passes in [gap reconciliation](gap-reconciliation-2026-10-03.md) qualify reviewed
assessment/reviewer identity and exact artifact/pack/model/SBOM/toolchain/target/
provenance/signing bindings. A formatted PASS cannot authorize publication.
Until enforcement exists, trusted review must reject missing evidence explicitly;
the source/report script's success alone is never the publishing decision.

A missing report, NOT RUN, unresolved critical/high finding, stale reviewed
commit, changed source or unverified target blocks readiness. Never fabricate
PASS to unblock a tag. Root PENTEST.md is private scratch: preserve reviewed
findings/resolutions in permanent reports, then remove scratch before release.

CI release workflow validates metadata only and has no publishing credentials.
Signed-tag trust and external release artifact signing receive explicit
qualification before publication; copied sibling signer files are not inherited
as Runasmidja authorization.

## Local pre-push and GitHub checks

Heavy qualification runs locally before pushing an implementation candidate:
container builds, exact-image provenance/scans/SBOMs, real external services,
resource/fault tests, and applicable browser/provider/fuzz/performance suites.
Use the actual candidate and record results and limitations in its assessment;
GitHub green alone cannot replace this evidence. Reuse unchanged evidence for
CI/documentation-only changes; rerun affected qualification after behavior,
image, build recipe, policy or relevant environment changes.

For the current v0.2 fixture, run these local commands as applicable (install
reviewed image tools first if absent):

```sh
python3 scripts/smoke_probe.py --container
python3 scripts/qualify_probe_wolfi.py
python3 scripts/build_sandbox.py --qualify
python3 scripts/stack_qualification.py
python3 scripts/qualification_bounds.py
```

Stack qualification admits exact images and builds PostgreSQL when no committed
receipt exists. Rebuild explicitly with `python3 scripts/build_postgres_image.py`
when qualifying changed build inputs; retained fixtures must not be silently
reset or reused across an image mismatch. Preserve their data and select a
separate profile as described in [local stack](local-stack.md).

For v0.2.3 OpenBao packaging, also run `python3 scripts/build_openbao_image.py`
when its recipe changes, and qualify a fresh default vault followed by the
[official/Wolfi retained-data switch round trip](local-stack.md#openbao-wolfi-profile-and-same-version-rollback-v023).
Full service qualification includes actual vault audit exhaustion/recovery.
Keep previous fixture custody; never reset secrets/data to make a check pass.
An interrupted switch retains a target-bound checkpoint; retry the same target.
Any new exact image requires fresh scans and explicit advisory evidence review.

Push/PR CI runs repository/whitespace checks, Rust formatting/Clippy/tests/docs,
no_std target checks, Python unit/regression tests, the small native smoke probe,
and dependency/license/advisory checks with Cargo inventories. The separate
hosted workspace runs debug code checks and supply checks. Keep release
profile tests and TLS exercises local. The job ceiling is
15 minutes, not a runtime promise. Do not add container builds, image scans or
service/browser/fuzz/performance qualification to the automatic push path.
The weekly/manual freshness workflow checks upstream metadata and installs
the pinned auditor to scan both Cargo lockfiles. A finding in either fails
the job. After the workflow policy passes, the upstream checks still run
if auditor installation or either audit fails. A cancelled run or a failed
bootstrap skips those checks. The manual release workflow only validates
source/report metadata.
Neither runs services.

CodeQL stays on GitHub Default setup, independently of Rust CI, using the default
query suite. Its runtime is GitHub-managed and may grow with the codebase; no
one-hour runtime guarantee or custom timeout is claimed. Do not introduce
advanced workflows or container builds into scanning. Review future expensive
checks for the same local/hosted split before enabling them.
