set -e
export TMPDIR=$D/tmp
for run in real1 real2 real3;do bash "$D/check" next "$run";done
SKYARC_RASTER=1 bash "$D/check" next real4
SKYARC_CASES=07,06 bash "$D/check" next real5
python3 -B bench/render023/verify.py mac "$D/conditions199.csv" "$D"/real{1,2,3,4,5}
export SKYARC_CASES=01,06,07 SKYARC_CLEAR_ONLY=1
bash "$D/check" next realSea1
SKYARC_REPLACE_TARGETS=1 bash "$D/check" next realSea2
SKYARC_REPLACE_TARGETS=1 SKYARC_RASTER=1 bash "$D/check" next realSea3
python3 -B bench/render023/verify.py mac "$D/sea199.csv" "$D"/realSea{1,2,3}
