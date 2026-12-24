"""Stop on failures of direction pairing and aliasing; selftest the raw-tail path."""
from fixed_recap import *
from stats import batch,pair
def raises(fn):
 try:fn()
 except AssertionError:return 1
 raise RuntimeError('did not reject expected fault')
t=[[('F',),('X',),('B',),('F',)],[('F',),('B',),('X',),('F',)]]
assert direction(t)==[['up']*4,['down']*4]
assert direction([t[0]+t[1]])==[['up']*4+['down']*4]
assert raises(lambda:direction([t[0],t[0]]))
assert raises(lambda:direction([t[1]]))
r=batch('t2a0up')
u=per(r[0],r[0]['poses']);v=per(r[1],r[1]['poses'])
for q_,expected in [(u,[13.4569,13.694,13.925]),(v,[13.7447,14.275,14.757])]:
 assert q_['reps']==133 and all(abs(q_[k]-j)<.00011 for k,j in zip(['rep_p95','rep_p99','rep_max'],expected)),q_
 assert q_['rep_p95']<q_['rep_p99']<=q_['rep_max'] and q_['rep_p95']>q_['pose_med_max']
print('sorting and chronological control OK. two raw 133-frame tail samples',u['rep_p95'],v['rep_p95'])
assert not set(d.name for d in A.glob('seq*-continuous.csv') if not (A/(d.name.split('-')[0]+'-paired.csv')).is_file())
print('No unpaired continuous groups.')
