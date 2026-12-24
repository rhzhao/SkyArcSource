#!/bin/bash
cd "$(dirname "$0")"
all=$(jot -w '%02d' -s , 56 1)
python3 -B run.py AA:time:2:02,23,25,27,44,54:more M03:time:2:09,11,23,25,27:reverse M03:photo:2:$all:full M03:stages:2:09,11,23,25,27 M03:motion:2:11,27 RA:photo:2:02,44,54:hit MA:photo:2:02,44,54:hit RA:time:2:02,44,54:hit MA:time:2:02,44,54:hit
