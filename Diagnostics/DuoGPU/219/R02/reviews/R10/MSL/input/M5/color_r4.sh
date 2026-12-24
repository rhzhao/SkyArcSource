#!/bin/zsh
# Four independent groups. No substitution for missing GC3 colors.
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR"
D=${D:-/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02}
out=${1:?new output directory}
mkdir "$out"
for p in 0 1; do
    i="$D/frames/b220/images"
    python3 -B prepare.py --gi220 --nora --plane color --a "$i"/nora0[123]/*-A-d${p}q1 \
        --b "$i"/gi01/*-G-d${p}q1 --out "$out/220-$p.json"
    i="$D/frames/b221/images"
    python3 -B prepare.py --gc3-221 --nora --plane color --a "$i"/nora{01b,02,03,04}/*-A-d${p}q1 \
        --floor --out "$out/221-$p.json"
    for build in 220 221; do
        rc=0
        python3 -B verify.py "$out/$build-$p.json" "$out/$build-$p" --summary || rc=$?
        [ "$rc" = 2 ] || exit 1
    done
done
