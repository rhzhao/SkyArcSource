set -eu
export SKYARC_STOCK=1
P="$D/stock"
cd "$D/jobs/FX04"; TMPDIR="$PWD" python3 -B "$K/lock.py" python3 -B bench.py > timing.json
cd "$K"
python3 -B nora.py A:1:1:photo:orig A:1:1:dark:sea Lake:1:1:photo:lake B:1:1:photo:candidate A:1:1:stages:flight1 B:1:1:stages:flight1 Lake:1:1:stages:flight1 A:0:1:photo:orig A:0:1:dark:sea Lake:0:1:photo:lake B:0:1:photo:candidate 
