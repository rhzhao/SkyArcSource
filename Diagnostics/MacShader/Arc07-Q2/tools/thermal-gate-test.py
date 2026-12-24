"""No renderer started. Exercise both ends of the actual time and image gate and verify all earlier times."""
from run5 import is_hot
import sys,itertools,json
from audit import M,A,rows
n=0
for x,y,z,r in itertools.product(range(4),range(4),range(4),(True,False)):
 frame=[{'heat':str(x),'heat_before':str(y)},{'heat':'0','heat_before':str(z)}]
 assert is_hot(frame,r)==(max(x,y,z)>(1 if r else 0));n+=1
for frame in ([],[{}],[{'heat':'0'}],[{'heat':'0','heat_before':'-1'}],[{'heat_before':'0','heat':'-2'}]):
 try:is_hot(frame,False)
 except (AssertionError,ValueError,KeyError):n+=1
 else:raise AssertionError('unknown heat allowed')
N=0
for t in rows(A/'all-trials.csv'):
 if t['status']=='complete' and t['read']=='0':
  assert not is_hot(rows(M/'runs'/t['name']/'observed.csv'),False) and t['thermal']=='0';N+=1
print('thermal pass',n,'controls;',N,'timings checked across all frames')
