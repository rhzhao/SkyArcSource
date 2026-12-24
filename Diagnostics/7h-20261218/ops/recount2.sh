set -eu
function reduce_families() {
   local dst="$H/$1";shift
   local runs=()
   for f in "$@";do if [[ -f "$f/valid" ]]; then runs+=("$f"); fi;done
   "$PY" "$B/measure.py" -o "$dst" "${runs[@]}" >"$dst.log"
   "$PY" "$B/gate.py" "$dst" |tee "$dst/pass.log"
}
reduce_families res-primary "$Y"/phone/res{Phase,Fly}{1..6} "$Y"/phone/tree{Phase,Fly}{1..5} "$Y"/phone/treePhase6 "$Y"/phone/treeFly8
reduce_families res-repeat "$Y"/phone/res{Phase,Fly}{7..12}
