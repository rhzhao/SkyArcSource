set -e
export TMPDIR=$D/tmp SKYARC_CASES=01,06,07 SKYARC_CLEAR_ONLY=1
bash "$D/check" targets sea1
export SKYARC_REPLACE_TARGETS=1
bash "$D/check" targets sea2
SKYARC_RASTER=1 bash "$D/check" targets sea3
python3 -B bench/render023/verify.py mac "$D/sea.csv" "$D"/sea{1,2,3}
