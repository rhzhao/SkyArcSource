set -e
export TMPDIR="$D/tmp"
bash "$D/batch" ship final
python3 bench/render022/export.py "$P" "$D"
for n in 1 2 3 4;do bash "$D/check" ship ship$n;done
SKYARC_RASTER=1 bash "$D/check" ship raster
SKYARC_CASES=07,06 bash "$D/check" ship reversed
python3 bench/render023/verify.py mac "$D/conditions.csv" "$D"/ship{1,2,3,4} "$D"/raster "$D"/reversed
