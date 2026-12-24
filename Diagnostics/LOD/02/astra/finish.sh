set -e
export LOD_HOME=$PWD
. ../env.sh
./census $1 >$1-risk.csv
python3 count.py $1 >$1-count.txt 2>logs/$1-count
bash render.sh $1
python3 check.py $1 >$1-check.txt
python3 pixels.py $1 >$1-pixels.txt 2>logs/$1-pixels
