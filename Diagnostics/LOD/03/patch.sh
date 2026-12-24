#!/bin/bash
# change.patch: everything the client needs, against the build 231 source. Laboratory hooks stay out.
set -euo pipefail
cd "$(dirname "$0")"; A=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/work/f231
{
for f in Cargo.toml Cargo.lock graphics/Cargo.toml graphics/src/apple/{geometry,host,mod,render,scene,ui}.rs platform/Apple/build-native.sh; do diff -u --label "a/$f" --label "b/$f" "$A/$f" "engine/$f" || true; done
(cd engine; for f in graphics/src/apple/distant.rs $(find crates/sky-lod -type f -not -name '.*' -not -path '*/target/*' | sort); do diff -u --label /dev/null --label "b/$f" /dev/null "$f" || true; done)
} > change.patch
wc -l change.patch
