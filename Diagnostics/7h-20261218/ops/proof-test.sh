set -eu
dir="$H/cache/$1"
mkdir "$dir"
export OUT="$dir" TMPDIR="$dir"
bash "$B/proxy/run.sh" > "$dir/tests.log" 2>&1 || { tail -18 "$dir/tests.log";exit 1; }
grep 'test result' "$dir/tests.log"
! grep -q FAILED "$dir/tests.log"
bash "$B/proxy/oracle/run.sh" > "$dir/oracle.log" 2>&1 || { tail -20 "$dir/oracle.log"; exit 1; }
grep -E 'SUMMARY|^Evidence|test result' "$dir/oracle.log"
SKYARC_PROXY_OUT="$dir/kovik" cargo test -p sky-arc --release --lib --locked kovik_proxy_replay -- --include-ignored --nocapture > "$dir/kovik.log" 2>&1 || { tail -18 "$dir/kovik.log"; exit 1; }
tail -5 "$dir/kovik.log"
