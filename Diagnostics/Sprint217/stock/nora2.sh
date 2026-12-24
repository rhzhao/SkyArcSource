set -e
export SKYARC_STOCK=1
cd "$K"
python3 -B nora.py B:1:1:stages:flight2 MixPH2glass:1:1:stages:flight2 MixPH3city_rt:1:1:stages:flight2 MixPH3all_shadow:1:1:stages:flight2 B:1:1:stages:flight3
python3 -B nora.py A:1:1:strip:check B:1:1:strip:check A:1:1:strip:control
