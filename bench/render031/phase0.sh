#!/bin/bash
set -eu
cd "$K"
export EXE=repro
for n in 0 1 2;do
  python3 -B serial.py bash M01/test.sh meter2 before$n 5 
  for key in '1:1' '0:1' '1:2' '0:2';do python3 -B serial.py python3 -B nora.py "A:$key:time:series$n";done
  python3 -B serial.py bash M01/test.sh meter2 after$n 5
done
