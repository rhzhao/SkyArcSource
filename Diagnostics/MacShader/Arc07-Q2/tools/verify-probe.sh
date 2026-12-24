#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
{ echo '#!/bin/zsh';echo 'cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/A/probe';sed -n '5,7p' jobs/A/probe/replay.sh; } >tools/probe-offline.zsh
grep -q 'xcrun .*metal' tools/probe-offline.zsh
! grep -q 'run_probe' tools/probe-offline.zsh || exit 1
python3 -Bu tools/slot.py probecompile zsh tools/probe-offline.zsh
(cd jobs/A/probe; python3 -Bu run_probe.py q2p1 F ap_FF ap_CC ap_FC ap_CF ap_GAP ap_GAPneg F --binary native03 --period 1 --read --pts 211,325,558,575)
python3 -Bu tools/audit.py q2p1
python3 -Bu tools/inspect3.py q2p1
(cd jobs/A/probe; python3 -B count.py q2p1)
