set -u
cd "$K"
focus="27,20,21,28,23,24,10,13"
python3 -B run.py AA:time:2:$focus:clean BBXvsXBB:time:2:$focus:clean Checked:time:2:$focus:clean Checked:photo:2:17,20,33:check Checked:motion:2:27,20,21,28,09,10,23,24:base AA:time:1:27,20,21,28,24,13,06,07:cal Checked:time:1:27,20,21,28,24,13,06,07:cal Checked:photo:1:$(jot -w '%02d' -s , 28 1):base
