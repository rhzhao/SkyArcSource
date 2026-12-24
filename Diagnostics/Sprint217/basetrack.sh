#!/bin/bash
set -eu
cd "$K"
ids=$(jot -w '%02d' -s , 56 1)
python3 -B run.py Checked:stages:2:27,20,21,28,09,10,23,24,13,06,07,14:base Checked:photo:2:$ids:base Checked:weather:2:27,20,21,28,10,24:base Checked:landing:2:01,02,03,04,05,06,07,08:base
