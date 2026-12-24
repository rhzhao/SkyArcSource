#!/bin/bash
set -eu;cd "$K"
export EXE=sight2
function measure(){
 local spec="$1"
 local dest="${spec%:*}"; dest="${dest%:*}";dest=$D/survey/${dest//:/-}-${spec##*:}
 if [[ -e $dest/ok ]];then return;fi
 python3 -B serial.py python3 -B survey.py "$spec"
}
for key in A Sunoff Sunlim Sunsplit_direct Sunsplit_bounce Sunsplit_sky Sunsplit_all;do
 measure "A:$key:1:photo:27,20,21,13,6,7:power1"
 measure "A:$key:1:stages:27,20,21,13,6,7:power1"
done
for n in 0 1 2;do
 for key in A Sunoff;do
 if [[ $n == 1 ]]; then pair="$key:A";else pair="A:$key"; fi
 measure "$pair:1:time:27,20,21,13,6,7:pwr$n"
 done
done
