#!/bin/bash
set -e
shots=03,06,07,09,11,17,20,21,23,25
bash "$B/recheck.sh" repair motion4 motion AGLZ "$shots"
bash "$B/recheck.sh" repair cost5 time AGL "$shots"
bash "$B/recheck.sh" repair cost6 time LGA "$shots"
