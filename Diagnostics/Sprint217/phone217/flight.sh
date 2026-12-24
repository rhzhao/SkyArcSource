set -euo pipefail
P="$D/phone217"
cd "$S"
python3 -B "$P/readback.py" after
for spec in "$@";do
 mode=${spec%:*}; period=${spec#*:}
 (cd "$K";python3 -B -c 'import duo217; duo217.verify()')
 date
 case $mode in
 nora*) python3 -Bu platform/Apple/duo-nora.py "$mode" --period "$period" --output "$P";;
 city|stages|timing|photos|shock) python3 -Bu platform/Apple/duo-flight.py "$mode" --period "$period" --output "$P";;
 tour) python3 -Bu "$P/tour217.py";;
 *) exit 2;;
 esac
done
date
