set -eu
P="$D/stock"
cd "$K"
export SKYARC_STOCK=1
python3 -B lock.py bash build.sh STREAM SEA > "$P/buildlab.log" 2>&1
mkdir "$P/regen"
(cd "$P/frozen/graphics"; OUT_DIR="$P/regen" python3 -B "$K/lock.py" "$P/replay" apple::review::generate_211 --ignored --exact --nocapture >"$P/regen.log" 2>&1)
(cd "$P/regen"; shasum -a 256 -c "$P/A1.sha256")
python3 -B lock.py python3 -B variants.py M03stable
python3 -B lock.py python3 -B candidate.py LGL S{01..13} > "$P/materials.log" 2>&1 || tail "$P/materials.log"
python3 -B lock.py python3 -B isolate.py > "$P/PHnames" || tail "$P/PHnames"
ids=27,20,21,28,09,10,23,24
python3 -B run.py AA:time:2:$ids:clean Checked:time:2:$ids:clean BBXvsXBB:time:2:$ids:clean AA:time:1:$ids:clean Checked:time:1:$ids:clean BBXvsXBB:time:1:$ids:clean
