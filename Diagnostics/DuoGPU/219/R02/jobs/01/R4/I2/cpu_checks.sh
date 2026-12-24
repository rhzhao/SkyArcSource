#!/bin/sh
# Private static and small CPU fixtures only. No build driver or device.
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
mkdir -p tmp motion/tmp evidence
python3 -B snapshot.py
for test in selftest map_test map_cpu meter_peer_test ledger_test r4_test compose_test motion/selftest evidence_build
do
    case "$test" in
        selftest) name=nora ;;
        map_test) name=map ;;
        map_cpu) name=slots ;;
        meter_peer_test) name=meter ;;
        ledger_test) name=ledger ;;
        r4_test) name=r4 ;;
        compose_test) name=compose ;;
        motion/selftest) name=motion ;;
        evidence_build) name=sources ;;
    esac
    python3 -B "$test.py" > "evidence/$name.log" 2>&1 || { cat "evidence/$name.log" >&2; exit 1; }
    tail -1 "evidence/$name.log"
done
