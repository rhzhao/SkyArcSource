#!/bin/bash
set -eu
cd "$K"
export SKYARC_STOCK=1 EXE=replay3
python3 -Bu nora.py M03stable:1:1:strip:roof B:1:1:strip:roof A:1:1:strip:roof
