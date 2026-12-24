#!/bin/bash
set -euo pipefail
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for phase in "$@"; do
 case $phase in
 numbers) python3 -Bu tools/fixed-public.py;;
 images) python3 -Bu tools/motion-appendix.py freeze; python3 -Bu tools/motion-appendix.py publish; python3 -Bu tools/appendix-index.py;;
 G) python3 -Bu tools/panel_ledger.py --images;;
 stream) python3 -Bu tools/transfer-exposure.py;;
 *) exit 3;;
 esac
done
