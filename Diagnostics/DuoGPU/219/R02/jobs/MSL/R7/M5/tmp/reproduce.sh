set -eu
cd tmp/rebuilt
export TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR"
for pair in field_review:fields crossread:crossread evidence_scope:scope build_index:builds handoff:handoff
do
    module=${pair%:*}
    file=${pair#*:}.json
    python3 -B "$module.py" "$TMPDIR/$file"
    cmp "$TMPDIR/$file" "../../evidence/$file"
    echo "identical $file"
done
sh run_checks.sh
