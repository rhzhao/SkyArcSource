set -e
export TMPDIR=$D/tmp
python3 -B bench/render023/verify.py phone "$D/phone200/verified.csv" "$D"/phone200/photos-*
python3 -B bench/render023/verify.py mac "$D/conditions200-order.csv" "$D"/dual{1,2,3,4,5} --report-only
python3 -B bench/render023/verify.py mac "$D/repeat200-order.csv" "$D"/repeat200-{1..10}
python3 -B bench/render023/verify.py mac "$D/sea200-order.csv" "$D"/dualSea{1,2,3}
