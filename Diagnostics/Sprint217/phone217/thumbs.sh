set -eu
cd "$D/phone217"
mkdir -p thumbnails
for p in nora-photos-217-*/;do
    label=$(python3 -B -c 'import json,sys;print(json.load(open(sys.argv[1]))["period"])' "${p}run.json")
    test -f "${p}metrics.json"
    mkdir "thumbnails/$label"
    for n in 01 02 03 04; do sips -Z 820 "${p}data/$n.png" --out "thumbnails/$label/$n.png" >/dev/null; done
done
