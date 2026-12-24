set -eu
for pair in field_review:fields crossread:crossread evidence_scope:scope build_index:builds handoff:handoff batch:batch commute:commute interop:interop
do
    module=${pair%:*}
    file=${pair#*:}.json
    python3 -B "$module.py" "$1/$file"
    if [ "$#" -eq 2 ]; then
        cmp "$1/$file" "$2/$file"
        echo "identical $file"
    fi
done
