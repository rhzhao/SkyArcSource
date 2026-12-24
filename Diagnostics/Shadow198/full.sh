set -e
export TMPDIR=$D/tmp
test "$(find "$D/phone200" -wholename '*/city-*/data/results.csv' |wc -l)" -eq 2
python3 -B platform/Apple/duo-flight.py photos --output "$D/sequence200"
