#!/bin/bash
set -eu
cd "$(dirname "$0")"
python3 -B run.py M03:weather:1:25 M03:photo:1:11,39,53 AA:time:1:11,25 M03:time:1:11,25 M07safe:stages:2:14,28 M05frag:stages:2:22 M01:stages:2:21 M06:stages:2:09 M03guard:time:2:23,25:more M03guard:motion:2:09,23
