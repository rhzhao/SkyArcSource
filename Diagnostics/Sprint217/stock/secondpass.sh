set -u
cd "$K"
export SKYARC_STOCK=1 Q=2 TAG=cal2 IDS=27,20,21,28
python3 -B run.py AA:stages:2:$IDS:cal2 BBXvsXBB:stages:2:$IDS:cal2 Checked:stages:2:$IDS:cal2
bash probes.sh MixPH1building MixPH2glass MixPH3city_rt MixPH3all_shadow MixPH3city_retry MixPH3relief_rt
for k in AA Checked BBXvsXBB M03stable SEA; do python3 -B run.py "$k:time:2:27,20,21,28,09,10,23,24:c2";done
