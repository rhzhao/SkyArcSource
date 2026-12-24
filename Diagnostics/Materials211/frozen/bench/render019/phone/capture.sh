#!/bin/bash
set -eu
[[ "$1" == --authorized ]]
shift
name=$1; mode=$2; arms=$3; ids=$4
shift 4
[[ $name =~ ^[a-zA-Z0-9-]+$ ]]
dest="$X/phone/$name"
q="$Z/phone"
python3 "$q/record.py" "$mode" "$dest" --authorized --build 189 --shots "$ids" --arms "$arms" "$@" > "$dest.log" 2>&1 || { tail -10 "$dest.log"; exit 1; }
tail -1 "$dest.log"
case "$mode" in
photos) python3 "$q/pixels.py" "$dest" ;;
stages|timing|flight) python3 "$q/reduce.py" "$dest" ;;
esac
