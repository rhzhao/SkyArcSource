#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
[[ "$PWD" == "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1/reply" ]] || exit 1
export TMPDIR="$PWD" PYTHONDONTWRITEBYTECODE=1
verify_inputs() {
    (cd ..
    echo '2b0cb47fbfb3fdd54562c54d6e4da1d27712ff1e269617645e0ca06c4842eef5  handoff.sha256' | shasum -a 256 -c -
    echo '00aceb0aa788f46b72b4f0724c1bf11a9e1128ad828e45eec45e89e9c2c72522  frozen.sha256' | shasum -a 256 -c -
    shasum -a 256 -c handoff.sha256
    shasum -a 256 -c frozen.sha256
    shasum -a 256 -c repeat.sha256)
}
verify_inputs > inputs-before.log
python3 shaders.py > shaders.log 2>&1
python3 build.py > proof.log 2>&1
python3 analyze.py > analysis.log 2>&1
verify_inputs > inputs-after.log
cmp inputs-before.log inputs-after.log
shasum -a 256 -c reproducible.sha256
