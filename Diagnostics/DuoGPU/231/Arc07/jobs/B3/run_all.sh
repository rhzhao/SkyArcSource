#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
[[ "$PWD" == "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B3" ]] || exit 1
mkdir -p "$PWD/tmp"
export TMPDIR="$PWD/tmp"
export PYTHONDONTWRITEBYTECODE=1

python3 -B run_sim.py > sim.log 2>&1
python3 -B b3_device_and_l1_audit.py > audit.log 2>&1
rm -rf "$PWD/tmp" && mkdir -p "$PWD/tmp"
shasum -a 256 b3_geom_simd_sim.rs run_sim.py b3_device_and_l1_audit.py run_all.sh geom_buckets.csv visible_materials.csv simd_analysis.csv tie_rule_compare.csv device_zone_audit.csv device_and_l1_audit.json > SHA256SUMS
cat sim.log
echo "---"
tail -n 30 audit.log
