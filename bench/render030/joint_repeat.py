"""Repeat all eight fixed arms together. Preserve the original mixed-thermal block."""
from joint_stats import D,ROOT,specs,run
from nora import trial
import fcntl,os
assert D==ROOT/'stock' and os.environ.get('EXE','replay')=='replay'
assert not any((D/'nora').glob('*-stages-fact*'))
with (ROOT/'serial.lock').open('a') as lk:
 fcntl.flock(lk,fcntl.LOCK_EX)
 for j,code in enumerate(specs['joint']):
  trial(f'{code}:1:1:stages:fact{j}')
run('fact')
