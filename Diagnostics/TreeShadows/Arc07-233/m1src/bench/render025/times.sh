#!/bin/bash
set -eu
cd "$(dirname "$0")"
python3 -B run.py M01:time:2:07,20,21,49 M02:time:2:01,24 M03:time:2:09,11,27 M04:time:2:01,49 M05:time:2:22 M06:time:2:09,37 M07:time:2:14,28 M07safe:time:2:14,28 RA:time:2:07,49 MA:time:2:07,49 RB:time:2:01,24 MB:time:2:01,24
