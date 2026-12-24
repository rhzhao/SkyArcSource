#!/bin/zsh
# MAIN THREAD ONLY, in a free compile window. CPU compilers, no GPU, cargo or device.
# Not run by A in r2. Writes this folder only.
set -uo pipefail
cd "${0:A:h}"; mkdir -p tmp out; export TMPDIR="$PWD/tmp"
R=/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc
python3 -B gen.py > out/gen.log && shasum -a 256 -c metal.sha256 > out/sha.log || exit 1
pids=(); names=()
go() { local n=$1; shift; "$@" > out/$n.log 2>&1 & pids+=($!); names+=($n) }
for l in daylight clear_dusk; do for c in H O G P W; do go semantics-$c-$l python3 -B semantics.py $c $l; done; done
go native python3 -B native.py 6
go contract zsh -c "python3 -B contract.py && $R --edition=2021 -O contract.rs -o tmp/contract && tmp/contract tmp/materials.bin slots"
bad=0
for i in {1..$#pids}; do if wait $pids[$i]; then echo "ok $names[$i]"; else echo "FAILED $names[$i], see out/$names[$i].log"; bad=1; fi; done
exit $bad
