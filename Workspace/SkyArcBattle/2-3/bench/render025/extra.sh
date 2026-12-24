#!/bin/bash
cd "$(dirname "$0")"
python3 -B run.py MCp:photo:2:43,44,45,46,47,50,51,52,53,54,55,56:rest MCpane:photo:2:01,02,03,04,05,08,09,10,11,12,13,14:rest MBfix:photo:2:01,10,11,15,22,24 MBfix:time:2:01,24 M05frag:time:2:22 M03guard:time:2:09,11,27
EXE=replay2 python3 -B run.py M04:landing:2:01,02,03,04,05,06,07,08
