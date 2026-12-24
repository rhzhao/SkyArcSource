# No privileged causal ordering within or across the observed fields.
parts={'illum':(13,),'ray':tuple(range(1,8)),'first':(8,11),'ordered':(9,12),'relief':(10,14)}
def mask(a,b):
 flags=[k for k,i in parts.items()if any(a[j]!=b[j]for j in i)]
 if a[0]>>31!=b[0]>>31:flags.insert(0,'branch')
 if (a[0]&0x7fffffff)!=(b[0]&0x7fffffff):flags.insert(0,'surface')
 return tuple(flags)
def event(a,b):
 fields=mask(a,b)
 if not fields:return 'unobserved'if a[0]>>31==0 else 'measured-words-equal'
 if fields==('first',):return 'first-only-ordered-equal'
 if 'ordered'in fields and 'ray'not in fields and 'surface'not in fields and 'branch'not in fields:return 'ordered-changed-same-ray'
 if 'relief'in fields and not set(fields)&{'surface','branch','ray','ordered'}:return 'terrain-change-same-city-words'
 return '+'.join(fields)
def keyrgba(t):return [(int(t)>>s)&255 for s in (16,8,0,24)]
def diff(u,v):return tuple(b-a for a,b in zip(keyrgba(u),keyrgba(v)))
def label(key):return f'{key[0]}_{key[2]}'
def details2(u,v,both):
 why=event(u,v)if both else 'different-instrumentation'
 return dict(fields='+'.join(mask(u,v))if both else 'surface-only-comparable',diagnostic=why,glassL=u[0]>>31,glassR=v[0]>>31,
             rayL=int(u[8]!=0),rayR=int(v[8]!=0),before=hexlog(u),after=hexlog(v))
def entry(i,j,kind,base,comm,counter,save=True):
 s=i[1];assert s==j[1]and i!=j
 a,b=index[i],index[j]
 assert set(a)&set(b)>=set(ini+colors)
 def same(k):return a[k][1]==b[k][1]
 different=[k for k in ini if not same(k)]
 root=dict(kind=kind,serial=s,left=label(i),right=label(j))
 row=dict(**root,inputs=8,input_diff='|'.join(different))
 auxpair=i[0][-1]!='F'and j[0][-1]!='F'
 both=auxpair and i[0][-1]==j[0][-1]
 branch=both and i[0][-1]=='W'
 for t in 'abcde':row[t]=int(not same(t))if both else ''
 row.update(dict(receiver_difference='',trace_difference='',main_overlap='',only_aux='',only_color=''))
 # Scan in rows. All quantities count physical screen coordinates once per pair.
 local={z:Counter()for z in ('visible','invisible')}
 screen=(1081,1536)
 delta_main=np.zeros(screen,bool);delta_trace=np.zeros(screen,bool)
 if auxpair:
  u,v=aux(i),aux(j)
  if not same('a'):
   rx=(u[0][:,:,0]&0x7fffffff)!=(v[0][:,:,0]&0x7fffffff)
   row['receiver_difference']=nz(rx)
   delta_trace|=rx
  else:row['receiver_difference']=0
  if both:
   for t,x,y in zip('abcde',u,v):
    if not same(t):delta_trace |= np.any(x!=y,axis=2)
   row['trace_difference']=nz(delta_trace)
 for t in colors:
  row[t]=0;row[t+'_peak']=0
  if same(t):continue
  first,last=(plane(key,t)[:,:,0]for key in (i,j))
  if t=='main':mainL,mainR=first,last
  active=first!=last
  if t=='main':delta_main[:]=active
  row[t]=nz(active)
  assert row[t]>0
  if t not in comm:comm[t]=active.copy()
  else:comm[t]|=active
  for y in range(first.shape[0]):
   xx=np.flatnonzero(active[y])
   if not len(xx):continue
   aa=first[y,xx].copy();bb=last[y,xx].copy()
   if t.endswith('Z'):peak=int(np.max(np.abs(aa.astype('i8')-bb.astype('i8'))))
   else:peak=int(np.max(np.abs(aa.view('u1').astype('i2')-bb.view('u1').astype('i2'))))
   row[t+'_peak']=max(row[t+'_peak'],peak)
   for x,l,r in zip(xx,aa,bb):
    change=diff(l,r)if not t.endswith('Z')else ('',)*4
    if save:base['changes'].writerow([kind,s,label(i),label(j),t,int(x),y,f'{int(l):08x}',f'{int(r):08x}',*change])
 if auxpair:
  row['main_overlap']=nz(delta_trace&delta_main)
  row['only_aux']=nz(delta_trace&~delta_main)
  row['only_color']=nz(delta_main&~delta_trace)
  for k,e in [('receiver-or-observed',delta_trace),('coincident',delta_trace&delta_main)]:
   if e.any():
    if k not in comm:comm[k]=e.copy()
    else:comm[k]|=e
  ys,xs=np.nonzero(delta_main|delta_trace)
  for y,x in zip(ys,xs):
   visible=bool(delta_main[y,x])
   l,r=flatten(u,y,x),flatten(v,y,x)
   if both:assert bool(mask(l,r))==delta_trace[y,x]
   rec=details2(l,r,branch)
   group='visible'if visible else 'invisible'
   local[group][rec['diagnostic']]+=1
   counter[group][rec['diagnostic']]+=1
   if save:base['overlap'].writerow([kind,s,label(i),label(j),int(x),int(y),int(visible),int(delta_trace[y,x]),*rec.values()])
  assert sum(local['visible'].values())==row['main']and sum(local['invisible'].values())==row['only_aux']
  assert row['main_overlap']+row['only_color']==row['main']
  if both:assert row['main_overlap']+row['only_aux']==row['trace_difference']
 row['color_changes']=json.dumps(local['visible'],sort_keys=True)if auxpair else ''
 row['without_color_change']=json.dumps(local['invisible'],sort_keys=True)if auxpair else ''
 return row
def selftest():
 def check(word,mode='W'):
  raw=np.array([word],dtype='<u4');condition(raw[:,:4],raw[:,4:8],raw[:,8:12],raw[:,12:14],raw[:,14:15],mode)
 bits=lambda v:struct.unpack('<I',struct.pack('<f',v))[0]
 u=[(1<<31)|(32<<24)|(1<<19)|1,bits(1100.),0,0,0,0,0,bits(1.),23,0x40000000|22,0,bits(5.),bits(5.),bits(.5),0]
 check(u)
 miss=u.copy();miss[8:]=[0x80000000,0x80000000,0x40000000|100,0,0,0,bits(7.)];check(miss)
 v=miss.copy();v[10]=0x80000000;v[14]=bits(12600);check(v)
 for k in range(63,68):
  v=[0]*15;v[0]=(k<<24)|(1<<19)|1;check(v,'C');assert details(v)['tag']==k
 for idx,val in [(0,0),(0,1<<31),(0,127<<24),(1,0),(1,bits(float('nan'))),(5,bits(9.)),(8,3720159),(8,0x40000001),(9,0x80000000),(9,24),(9,0x40000000),(10,0xc0000002),(10,0x40000000|1318381),(11,bits(.1)),(12,bits(7.)),(13,bits(float('nan'))),(14,bits(1.))]:
  bad=u.copy();bad[idx]=val
  try:check(bad)
  except AssertionError:negative.append(dict(field=idx,value=val,result='rejected'));continue
  raise AssertionError((idx,val))
 for idx in (0,1,4,8,11,13,14):
  v=[0]*15;v[idx]=0x80000000
  try:check(v,'C')
  except AssertionError:negative.append(dict(field=idx,value=v[idx],result='C-rejected'));continue
  raise AssertionError(idx)
 for idx,why in enumerate(['surface']+['ray']*7+['first','ordered','relief','first','ordered','illum','relief','branch']):
  v=u.copy();v[idx%15]^=1 if idx<15 else 1<<31
  assert mask(u,v)==mask(v,u)==(why,)
  negative.append(dict(field=idx%15,value=v[idx%15],result=why))
 v=u.copy();v[8]+=1;check(v);assert event(u,v)=='first-only-ordered-equal'
 v[13]=bits(.25);assert event(u,v)=='illum+first'
 v=miss.copy();v[14]=bits(8.);check(v);assert event(miss,v)=='terrain-change-same-city-words'
 v=u.copy();v[9]-=1;check(v);assert event(u,v)=='ordered-changed-same-ray'
 assert event(u,u)=='measured-words-equal'and event([0]*15,[0]*15)=='unobserved'
 assert diff(0xfff80111,0xff100312)==(-232,2,1,0)
 assert diff(0xff100312,0xfff80111)==(232,-2,-1,0)
 # Exercise real entry() on a sparse synthetic one-row twin, never mutating the measured input.
 unit(u)
def unit(u):
 global plane
 old=plane;keys=[('test-W',0,r)for r in (0,1)]
 images=[{},{}]
 try:
  for side,key in enumerate(keys):
   data={k:(None,0)for k in ini+colors+list('abcde')};index[key]=data
   for t in ['main',*'abcde']:
    images[side][t]=np.zeros((1081,1536,sizes[t][0]//6144),dtype=np.uint32)
    data[t]=(None,side)
   for x in (0,1,2,3):
    ix=0
    for t in 'abcde':
     dest=images[side][t];n=dest.shape[2];dest[0,x]=u[ix:ix+n];ix+=n
  images[1]['main'][0,:3,0]=1
  images[1]['c'][0,0,0]+=1
  images[1]['c'][0,3,0]+=1
  images[1]['d'][0,0,1]+=1
  images[0]['a'][0,2,0]^=0x80000000
  plane=lambda key,t:images[key[2]][t]
  groups={x:Counter()for x in ('visible','invisible')}
  r=entry(*keys,'synthetic',{}, {},groups,False)
  assert groups=={'visible':{'illum+first':1,'measured-words-equal':1,'branch':1},'invisible':{'first-only-ordered-equal':1}}
  assert (r['main'],r['trace_difference'],r['main_overlap'],r['only_color'],r['only_aux'])==(3,3,2,1,1)
 finally:
  plane=old
  for k in keys:index.pop(k,None)
def main():
 assert len(sys.argv)==2 and sys.argv[1]in groups
 case=sys.argv[1];runs=groups[case]
 serials,n=(pilot,1)if case=='pilot'else (allserial,4)
 out=A/('observe-'+case);assert out.resolve()==out and not out.exists()
 start();selftest();take(Path(__file__).resolve())
 prior=decimal.Decimal(0)
 for name in runs:prior=read(name,prior,serials,n)
 seq=defaultdict(list)
 for name in runs:
  for s in serials:
   for a,b in itertools.combinations(range(n),2):seq[name].append(((name,s,a),(name,s,b)))
 for r1,r2 in itertools.combinations(runs,2):
  for s in serials:
   for i in range(n):seq[r1+'__'+r2].append(((r1,s,i),(r2,s,i)))
 out.mkdir()
 sums=[]
 with (out/'changes.csv').open('x')as changed,(out/'overlap.csv').open('x')as observed:
  base={'changes':csv.writer(changed),'overlap':csv.writer(observed)}
  prefix=['kind','serial','left','right']
  base['changes'].writerow(prefix+['channel','x','y','before','after','dR','dG','dB','dA'])
  base['overlap'].writerow(prefix+['x','y','visible','trace_changed','fields','diagnostic','glassL','glassR','rayL','rayR','before','after'])
  for name,ii in seq.items():
   gg=[];counter={z:Counter()for z in ('visible','invisible')};unions=Counter()
   for s in serials:
    curr={}
    for p,q in ii:
     if p[1]==s:gg.append(entry(p,q,name,base,curr,counter))
    unions.update({k:nz(m)for k,m in curr.items()})
   comparisons.extend(gg)
   rec=dict(kind=name,pairs=len(gg),mismatched_inputs=sum(bool(q['input_diff'])for q in gg))
   for t in colors+['receiver_difference','trace_difference','main_overlap','only_color','only_aux']:
    v=[z[t]for z in gg if z[t]!='']
    rec[t+'_pairs']=nz(v)if v else '';rec[t+'_sum']=sum(v)if v else ''
    if t in colors:
     rec[t+'_peak']=max(z[t+'_peak']for z in gg)
     rec[t+'_union']=unions[t]
   for k in ('receiver-or-observed','coincident'):rec[k+'_union']=unions[k]if gg[0]['main_overlap']!=''else ''
   rec['main_serials']=' '.join(str(s)for s in serials if any(z['main']and z['serial']==s for z in gg))
   rec['where_visible']=json.dumps(counter['visible'],sort_keys=True)if gg[0]['main_overlap']!=''else ''
   rec['where_invisible']=json.dumps(counter['invisible'],sort_keys=True)if gg[0]['main_overlap']!=''else ''
   sums.append(rec);print(name,[(t,rec[t+'_pairs'],rec[t+'_sum']) for t in colors+['receiver_difference','trace_difference','main_overlap']if rec[t+'_sum']],rec['where_visible'],rec['where_invisible'],flush=True)
 assert len({(r['left'],r['right'],r['serial'])for r in comparisons})==len(comparisons)==len(serials)*(len(runs)*n*(n-1)//2+len(runs)*(len(runs)-1)*n//2)
 for fn,tab in [('frames',frames),('fields',fields),('counts',stats),('pairs',comparisons),('summary',sums),('historical',locations),('negative',negative)]:put(out/(fn+'.csv'),tab)
 (out/'inputs.sha256').write_text(''.join(f'{h}  {p}\n'for p,h in sorted(pins.items())))
 (out/'results.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n'for p in sorted(out.iterdir())))
 print('unique files',len(pins),'frames',len(frames),'pairs',len(comparisons),'historical',len(locations),'agree',sum(r['agree']for r in locations))
if __name__=='__main__':main()
