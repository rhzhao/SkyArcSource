set -e
cd "$K"; export SKYARC_STOCK=1
EXE=replay3 python3 -Bu nora.py A:1:1:strip:late SEA:1:1:strip:late A:1:1:strip:later
M217_HALF=1 python3 -Bu run.py Checked:motion:2:28,14:tip BBXvsXMixS13:motion:2:28,14:tip
