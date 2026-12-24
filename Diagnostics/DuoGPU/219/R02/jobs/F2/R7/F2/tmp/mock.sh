set -eu
mock="$J/tmp/$1"
(cd "$mock/input"; shasum -a 256 -c ../input.sha256) >"$mock/outer.log"
cp -R "$mock/input/F2" "$mock/rebuilt"
(cd "$mock/rebuilt"; bash replay.sh rebuild >"$mock/rebuilt.log")
tail -1 "$mock/rebuilt.log"
(cd "$mock/input"; shasum -a 256 -c ../input.sha256) | cmp - "$mock/outer.log"
