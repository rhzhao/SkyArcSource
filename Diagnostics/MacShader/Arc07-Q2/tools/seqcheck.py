"""Trial-flow verifier, including all pairs between neighboring no-change baselines.
Run on completed Mac sequences only. Keep the independent checker's raw transcript."""
from audit import *
import subprocess
def check(name):
 b=batch(name,1)
 assert len(b)>=2 and b[0]['tag']==b[-1]['tag'] in ('F','XF')
 receipt = A/(name+'-seq-proof.txt')
 refs=[j for j,d in enumerate(b) if d['tag'] in ('F','XF')]
 bad=0
 with receipt.open('w') as out:
  for lo,hi in zip(refs,refs[1:]):
   for i in range(lo+1,hi+1):
    v=b[i]
    for k in ([lo] if i==hi else [lo,hi]):
     u=b[k]
     assert all(z['seq'] and z['pts']==list(range(z['pts'][0],z['pts'][-1]+1)) for z in [u,v])
     args=[str(x) for t in (u,v) for x in [t['root'],M/'logs'/(t['name']+'.log')]]
     r=subprocess.run([sys.executable,'-B',str(M/('jobs/E1/x2/check.py' if v['binary'].startswith('x') else 'jobs/E2/r1/check_sequence.py')),*args],capture_output=True,text=True)
     print(u['name'],v['name'], r.returncode,r.stdout,r.stderr,file=out)
     if r.returncode:bad+=1
 print(name,len(b),'sequences, rejected comparisons:',bad)
 assert not bad,receipt
if __name__=='__main__':
 for n in sys.argv[1:]:check(n)
