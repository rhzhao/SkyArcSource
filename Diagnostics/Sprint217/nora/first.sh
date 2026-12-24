set -e
export EXE=replay2
cd "$K"
python3 -B lock.py bash build.sh STREAM SEA
python3 -B nora.py A:1:1:photo:fit2 A:0:1:photo:fit2 A:1:1:stages:fit2
