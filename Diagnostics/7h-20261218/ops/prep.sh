set -eu
for mode in default settle empty small night full; do
    unset SKYARC_PREFLIGHT
    if [ "$mode" != default ];then export SKYARC_PREFLIGHT="$mode";fi
    tag="prep-${mode}-$1"
    bash "$B/conditions.sh" "$tag" "$1" clear
    grep '^PREP ' "$H/ops/$tag.log" || true
done
