set -eu
for id in 06 07; do
for j in 1 2 3;do
for mode in quick-night quick-day default;do
    unset SKYARC_PREFLIGHT
    if [ "$mode" != default ]; then export SKYARC_PREFLIGHT="$mode";fi
    tag="batch-$mode-$id-$j"
    bash "$B/conditions.sh" "$tag" "$id" clear
    grep '^PREP ' "$H/ops/$tag.log" || true
done
done
done
