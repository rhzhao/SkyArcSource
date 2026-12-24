# Source in a shell providing capture_lab. Designed to run with an authorized, installed 187.
set -e
capture_lab 187 tNight photos 43,44,45,46,47,48,49,50,51,52,53,54,55,56 AATA
python3 "$U/pixels.py" "$P/tNight"
capture_lab 187 tCost stages 48,49,54 ATF --samples 10
capture_lab 187 tCostR stages 54,49,48 ATF --samples 10 --reverse
