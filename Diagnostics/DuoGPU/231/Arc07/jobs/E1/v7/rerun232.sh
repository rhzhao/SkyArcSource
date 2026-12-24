#!/bin/zsh
set -eu
cd "${0:A:h}"
test "$PWD" = '/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/v7'
test -d '/Volumes/VOL 2026/External Cached/SkyArc'
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1 CARGO_NET_OFFLINE=true
export PATH="/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin:$PATH"
sample="${1:?provide a new alphanumeric sample folder name}"
[[ "$sample" =~ ^[a-zA-Z0-9]+$ ]] && [[ ! -e "samples/$sample" ]] || exit 2
python3 -B cpu232.py "$sample"
python3 -B archive221.py "$sample"
python3 -B base232.py "$sample"
python3 -B basecheck232.py "$sample"
python3 -B typecheck232.py "$sample"
python3 -B sidecar232.py "$sample"
for script in sample232 negative232 compare_test232 counterexamples232 ledger232 controls232 historical232
do
    case $script in
        sample232) log=positive ;;
        negative232) log=negative ;;
        compare_test232) log=comparison ;;
        counterexamples232) log=counterexamples ;;
        ledger232) log=ledger ;;
        controls232) log=controls ;;
        historical232) log=historical ;;
    esac
    python3 -B "$script.py" "$sample" > "samples/$sample/$log.log" 2>&1
    tail -8 "samples/$sample/$log.log"
done
python3 -B savecheck232.py "$sample" > "samples/$sample/savecheck.log" 2>&1
tail -1 "samples/$sample/savecheck.log"
python3 -B transition232.py "$sample" > "samples/$sample/patchcheck.log" 2>&1
tail -1 "samples/$sample/patchcheck.log"
python3 -B evidence232.py "$sample" --create
python3 -B evidence232.py "$sample"
