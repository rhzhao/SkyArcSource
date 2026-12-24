set -e
export TMPDIR=$D/tmp
for arg in "$@"; do
 id=${arg%:*}; w=${arg#*:}
 echo "Testing shot $id weather $w"
 python3 -B platform/Apple/duo-flight.py photos --shot "$id" --photo-weather "$w" --output "$D/phone"
done
