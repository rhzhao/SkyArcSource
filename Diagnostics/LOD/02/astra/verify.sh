set -eu
for f in data/dense/*.lod;do cmp "$f" "data/verified/${f##*/}" && echo "$f OK";done >logs/compare-pages
bash render.sh verified
python3 check.py verified >verified-check.txt
python3 pixels.py verified >verified-pixels.txt
python3 count.py verified >verified-count.txt
for f in runs/dense/*.png; do cmp "$f" "runs/verified/${f##*/}" && echo "$f OK"; done >logs/compare-png
diff -u runs/dense/quality.csv runs/verified/quality.csv
