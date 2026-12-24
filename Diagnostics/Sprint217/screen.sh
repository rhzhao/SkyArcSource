set -u
cd "$K"
python3 -B run.py BBXvsXBB:time:2:27,20,21,28,24,23,10,13:repeat3 AA:time:2:27,20,21,28,24,23,10,13:repeat3 Checked:time:2:27,20,21,28,24,23,10,13:repeat3 
for i in 02 08 13 01 03 04 05 06 07 09 10 11 12; do
 ids=27,20,21,28
 case $i in
  05|06|11) ids=27,23,25,09,10;;
  08) ids=27,22,24,10;;
  13) ids=28,14,27;;
  12) ids=28,14,24,27;;
  07) ids=27,15,20,01;;
  10) ids=27,15,16,20;;
 esac
 python3 -B run.py BBXvsXMixS$i:photo:2:$ids:screen BBXvsXMixS$i:time:2:$ids:screen 
done
