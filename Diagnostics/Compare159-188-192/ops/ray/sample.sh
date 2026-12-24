set -e
cd "$D/ops/ray"
clang++ -O3 -std=c++17 -fno-fast-math -fno-math-errno -fno-omit-frame-pointer -fno-strict-aliasing -fmodules-cache-path="$TEMP_ROOT/ModuleCache159" hit.cpp -o "$TEMP_ROOT/test-rays"
"$PY" rays.py
cd "$TEMP_ROOT"
./test-rays sun-rays.txt "$D/ops/ray/probe.csv"
ALL_TRI=1 ./test-rays sun-rays.txt "$D/ops/ray/all-probe.csv"
CLASS2=1 ALL_TRI=1 ./test-rays sun-rays.txt "$D/ops/ray/layer2.csv"
