set -u
cd "$K"
export SKYARC_STOCK=1 Q=2 TAG=primary IDS=27,20,21,28
python3 -B run.py AA:stages:2:$IDS:launch BBXvsXBB:stages:2:$IDS:launch Checked:stages:2:$IDS:launch
bash probes.sh MixPH1building MixPH3city_rt MixPH2glass MixPH3all_shadow MixPH1terrain MixPH1vegetation MixPH1water MixPH1aircraft MixPH2pane MixPH2indirect MixPH2fog
python3 -B stage_table.py "$D/stock/stage1.csv"
