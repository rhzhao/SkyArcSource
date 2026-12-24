set -eu
for k in A B A2; do
 bash bench/render022/run.sh motion$k motion "${k:0:1}" 06,20,21,22
done
python3 bench/render022/pixels.py "$T" motion A2 B >"$T/motion-diff.log"
