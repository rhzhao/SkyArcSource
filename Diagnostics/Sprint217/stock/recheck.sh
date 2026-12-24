set -u
cd "$K"
export SKYARC_STOCK=1
for mask in 00 11 10 01; do python3 -B bound_run.py "$mask:photo:2:21:hot";done
for mask in 10 01; do python3 -B bound_run.py "$mask:photo:2:27,20,28,13,06,07,14:rest";done
for mask in 00 01 10 11; do python3 -B bound_run.py "$mask:time:2:27,20,21,28,13,06,07,14:time";done
