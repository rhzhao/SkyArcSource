#!/bin/zsh
# Re-review entry. CPU only, about 20 s, writes only inside this directory.
cd "${0:A:h}"; mkdir -p tmp; export TMPDIR=$PWD/tmp
p=(); for c in "test_air.py:test_air.log" "real.py:real.log" "images.py:images.log" "negative.py real:tmp/n1" "negative.py images:tmp/n2"; do
  (python3 -B ${=c%%:*} > ${c##*:} 2>&1) & p+=($!); done
s=0; for i in $p; do wait $i || s=1; done
cat tmp/n1 tmp/n2 > negative.log
tail -n1 test_air.log; tail -n3 real.log; tail -n1 images.log; grep -c '^OK' negative.log; echo "exit $s (0: every result as declared. It is not a pass for any library or image.)"; exit $s
