#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/cargo_inventory.py
# Fixture OS/Go/C/native inventories are generated and gated by image_gate.py,
# retained locally under .local/image-evidence; review before copying public SBOMs.
# This Cargo inventory alone does not establish fixture supply-chain readiness.
