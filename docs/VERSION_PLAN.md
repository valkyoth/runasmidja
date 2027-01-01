# Runasmidja Version Plan

The authoritative [release plan](RELEASE_PLAN.md) links every detailed handoff.

Pre-1.0: 0.1.0 through 0.400.0, then actual further passes starting at v0.401.0 as required. RCs and 1.0 are evidence gates, not dates.

The [phase data](roadmap/phase-z.json) and remaining phase files preserve source-version mappings, predecessors, original acceptance and additive strict verification. Regenerate with `python3 scripts/build_plan.py`; every original baseline release has at least one mapped owner.

Signed through v0.10.0. After the v0.10.1 patch, development checkpoints run through v0.12.0. Each commit preserves an independent test boundary for later assessment.

Owners through v0.371.0 are unchanged. [O2](releases/phase-o2.md) covers v0.372.0–v0.378.0 migration checks. [O3](releases/phase-o3.md) covers v0.379.0–v0.385.0 guidance and optional assistance. [P](releases/phase-p.md) moves from v0.372.0–v0.386.0 to v0.386.0–v0.400.0.

The [earlier gap reconciliation](gap-reconciliation-2026-10-03.md) retains its historical numbering. See the [review](review-2027-01-01.md) for updated owners.
