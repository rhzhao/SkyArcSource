set -eu
cd "$D"
for x in "$@"; do mode=${x%:*}; a=${x#*:}; arm=${a:0:1}; period=${a:1:1}
 echo "$(date +%T) $mode $a" | tee -a progress.log 
 ARM="$arm" python3 -Bu phone.py "$mode" --period "$period" --output "$D/$mode/$a" >>progress.log 2>&1 || { tail -10 progress.log; exit 1; }
 tail -1 progress.log
done
