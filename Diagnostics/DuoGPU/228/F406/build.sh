#!/bin/bash
. ./env.sh
n=$1
test "$n" -ge 228 && test "$n" -le 230 || exit 1
test ! -f STOP
export W="$P/work/f$n" H="$P"
export SKYARC_EXPERIMENT219=on
for stage in "${@:2}"; do
  tag=b$n
  if [ "$stage" = cpu ]; then bash "$S/bench/render033/build.sh" cpu "$tag" lab218::tests::
  else bash "$S/bench/render033/build.sh" "$stage" "$tag"; fi
done
