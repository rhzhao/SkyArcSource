#!/bin/bash
set -eu
cd "$K"
export EXE=skyLight2 SS07=1 SS07_AUDIT=1
for mode in upload prepare audit; do
  export SS07_FAIL=$mode
  dir=$D/survey/A-Ss2audit-1-photo-fail$mode
  if [ ! -f "$dir/ok" ]; then
   python3 -B serial.py python3 -B survey.py "A:Ss2audit:1:photo:27,21,20,13,7,6:fail$mode"
  fi
  grep 'hardware RT' "$dir/log"
  test "$(grep -c 'SS07 bypass' "$dir/log")" -eq 2
  ! grep -q 'ready=true' "$dir/log" || exit 1
  awk -F, 'NR>1 {for(i=7;i<=14;i++)if($i!=0)exit 1} END{if(NR<7)exit 1}' "$dir/ss07.csv"
  echo "$mode verified"
done
