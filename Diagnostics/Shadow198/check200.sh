set -e
export TMPDIR=$D/tmp
for run in dual1 dual2 dual3;do bash "$D/check" dual "$run";done
SKYARC_RASTER=1 bash "$D/check" dual dual4
SKYARC_CASES=07,06 bash "$D/check" dual dual5
python3 -B bench/render023/verify.py mac "$D/conditions200.csv" "$D"/dual{1,2,3,4,5}
export SKYARC_CASES=01,06,07 SKYARC_CLEAR_ONLY=1
bash "$D/check" dual dualSea1
SKYARC_REPLACE_TARGETS=1 bash "$D/check" dual dualSea2
SKYARC_REPLACE_TARGETS=1 SKYARC_RASTER=1 bash "$D/check" dual dualSea3
python3 -B bench/render023/verify.py mac "$D/sea200.csv" "$D"/dualSea{1,2,3}
