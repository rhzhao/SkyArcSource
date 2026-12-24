#!/bin/bash
set -euo pipefail
cd "$K"
if ! test -d "$D/levelSwitch"; then python3 -B serial.py python3 -B DUO218/cut31.py;fi
if ! test -f "$D/bin/switch31";then python3 -B serial.py bash build.sh switch31 levelSwitch;fi
if ! strings "$D/bin/switch31" |grep -F 'pulse_restore=' >"$D/logs/restore31.tag";then exit 1;fi
export RESTORE_MODE=pulse
bash DUO218/exit31.sh "$@"
