"""Independent evidence guards. Timeline endpoints are ns, not frame time labels."""
from reader import *
from overlap import duration,merge,owns,V,F
from tempfile import TemporaryDirectory
from itertools import combinations
import hashlib
import subprocess
if not __debug__:raise RuntimeError()
def arithmetic(a,b):return max(0,min(a[1],b[1])-max(a[0],b[0]))
def direct(cmd,branch,index,targets,seeds):
 pieces=[]
 for q in targets:
  if q[0]!=cmd or q[1]!=branch:continue
  i=q[2];a,b=q[3:]
  for k,x,y in seeds[branch]:
   if k==i or x>=b:continue
   if y<=a:continue
   pieces.append((max(x,a),min(y,b)))
 return duration(pieces)
def fixture():
 def fmt(body):return '<node><schema name="s"><col><mnemonic>value</mnemonic></col></schema>'+body+'</node>'
 with TemporaryDirectory(dir=D/'tmp') as loc:
  path=Path(loc)/'check.xml'
  path.write_text('<trace>'+fmt('<row><n fmt="a" id="1">  \n  </n></row><row><n ref="1"/></row>')+fmt('<row><n id="1" fmt="b">9007199254740993</n></row>')+'</trace>')
  assert [r['value']for r in collection(path,'s')]==['a','a','9007199254740993']
  path.write_text('<trace>'+fmt('<row><n id="1">7</n></row>')+fmt('<row><n ref="1"/></row>')+'</trace>')
  try:list(collection(path,'s'))
  except AssertionError:pass
  else:raise ValueError('reference escaped its own node')
 for level in ['-O','-OO']:
  run=subprocess.run([sys.executable,level,'-B','-c','import reader'],cwd=Path(__file__).parent,capture_output=True)
  assert run.returncode!=0 and 'non-optimized' in run.stderr.decode()
def main(folder):
 fixture()
 w=M/folder;pre=M/'swept2'
 frames=read(w/'frames.csv');old=read(pre/'frames.csv')
 assert len(frames)==831 and all(a['cmd']==b['cmd'] for a,b in zip(frames,old))
 all_parts=list(raw('metal-gpu-intervals'));encoder={r['encoder-id']for r in target('metal-application-encoders-list')}
 by=defaultdict(list);seeds=defaultdict(list)
 for k,row in enumerate(all_parts):
  a=int(row['start']);b=a+int(row['duration']);cmd=row['cmdbuffer-id'];branch=row['channel-name']
  seeds[branch].append((k,a,b))
  if row['process']==proc and row['encoder-id']in encoder:by[cmd].append((cmd,branch,k,a,b))
 # Deliberately pairwise interval intersection, independent of event-set logic.
 change=Counter()
 for row,pr in zip(frames,old):
  cmd=row['cmd'];assert by[cmd]
  for col,branch in [('sameF_ns',F),('sameV_ns',V)]:
   check=direct(cmd,branch,0,by[cmd],seeds)
   assert check==int(row[col]),(row['serial'],branch)
   if check!=int(pr[col]):
    change[col+'_rows']+=1;change[col+'_over']=change[col+'_over']+int(pr[col])-check
 assert dict(change)==dict(sameF_ns_rows=702,sameF_ns_over=62596088)
 assert all((w/f).read_bytes()==(pre/f).read_bytes() for f in ('parts.csv','stage.csv','unknown.csv'))
 s=read(w/'fragment-slices.csv');old_s=read(pre/'fragment-slices.csv')
 assert len(s)==len(old_s)
 assert all(t['retain']==p['retain']and (not t['filter'])==(t['retain']=='True')for t,p in zip(s,old_s))
 gaps=[(r['serial'],r['stage'],r['largest_gap_ns'])for r in s if r['retain']=='True'and r['continuous']=='False']
 assert sorted(gaps)==[('790','Articulated aircraft sunlight','708'),('790','Foliage sunlight','2250')]
 r=read(w/'device-rt.csv');r0=read(pre/'device-rt.csv')
 assert len(r)==len(r0) and all(all(a[k]==v for k,v in b.items())for a,b in zip(r,r0))
 missing=[int(row['serial'])for row in frames if row['eligible']=='True'and row['entirely_out']=='1']
 assert missing==list(range(845,853))
 x={int(t['serial']):int(t['sameF_ns']) for t in frames};assert x[23]==107833 and x[696]==139333
 clip=(297452625,297483291);part=by[next(r['cmd']for r in frames if r['serial']=='23')]
 assert not any(arithmetic(clip,v[3:])for v in part if v[1]==F)
 assert sum(arithmetic(clip,v[3:]) for v in part if v[1]==V)==30666
 assert sum(1 for v in seeds[F]if arithmetic(clip,v[1:])==30666)==2
 print(json.dumps(dict(rows=len(frames),fragment_cells=len(s),device_rows=len(r),errors_corrected=change,overlap_mismatches=0,retained_with_gaps=gaps,missing_valid=missing,only_active_cmd=True),indent=1))
if __name__=='__main__':main(sys.argv[1])
