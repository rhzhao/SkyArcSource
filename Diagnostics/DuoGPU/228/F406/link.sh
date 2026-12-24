#!/bin/bash
. ./env.sh
b=$1
shift
cd "$P/work/f$b/graphics/src/apple/bench219"
for a in "$@";do
    file="$P/logs/link-$b-$a.log"
    test ! -e "$file"
    "$P/tmp/link" "$a"/*.metal > "$file" 2>&1
    test "$(grep -c ' OK$' "$file")" = 10
    echo "$a linked"
done
