#!/bin/bash
cd "$(dirname "$0")"
python3 -B run.py M02wave:photo:2:01,15,24,43 M02shade:photo:2:01,15,24,43 M05frag:photo:2:08,22,36,50 M03guard:photo:2:09,11,23,25,27 M07safe:motion:2:28 M05frag:motion:2:22 M01:motion:2:21 M02shade:motion:2:15 
