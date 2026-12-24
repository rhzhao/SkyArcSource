set -eu
cd "$K"
export SKYARC_STOCK=1
python3 -B bound_run.py 00:photo:2:27,20,21,28,13,06,07,14:w 01:photo:2:27,20,21,28,13,06,07,14:w
python3 -B bound_run.py 00:time:2:27,20,21,28,13,06,07,14:w 01:time:2:27,20,21,28,13,06,07,14:w 10:time:2:27,20,21,28,13,06,07,14:w 11:time:2:27,20,21,28,13,06,07,14:w
