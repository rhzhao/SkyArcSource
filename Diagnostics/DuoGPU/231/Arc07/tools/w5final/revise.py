from pathlib import Path
import hashlib
P=Path(__file__).resolve().parent;D=P.parents[1]
f=D/'tools/watch2/measure.py'
assert __debug__ and hashlib.sha256(f.read_bytes()).hexdigest()=='051089ea0d7600eb11d64ceab9a16762239dc7e743e4b4b33fe69023374806a9'
s=f.read_text()
def put(old,new):
 global s
 assert s.count(old)==1,old
 s=s.replace(old,new)
def sect(a,b,replacement):
 global s
 i=s.index(a);j=s.index(b,i)
 s=s[:i]+replacement+s[j:]
put('assert not ((~g)&(reached|(relief!=0))).any()',"""assert not ((~g)&(reached|(relief!=0))).any()
 # Glass here always passes water=false, so terrain follows the city call and a direction.y test.
 assert not ((~reached)&(relief!=0)).any()
 assert not ((relief!=0)&(b[:,2].view('<f4')>np.float32(.78))).any()""")
put('assert np.isfinite(rd).all() and not e[~invoked].any()',"""assert np.isfinite(rd).all() and not e[~invoked].any()
 assert (rd[relief==0x80000000]>6).all()""")
sect("parts={'illum'",'def keyrgba',"""MISS=0x80000000
def mask(a,b):
 # Categories are a lossless list of concurrent differences, never a ranked cause.
 out=[]
 if (a[0]&0x7fffffff)!=(b[0]&0x7fffffff):out.append('surface')
 if a[0]>>31!=b[0]>>31:out.append('branch')
 for key,j in [('illum',13),('bound',1),('originX',2),('originY',3),('originZ',4),('dirX',5),('dirY',6),('dirZ',7),('first_id',8),('first_t',11),('ordered_t',12)]:
  if a[j]!=b[j]:out.append(key)
 if (a[9]&0xbfffffff)!=(b[9]&0xbfffffff):out.append('ordered_id')
 if (a[9]^b[9])&0x40000000:out.append('accepted')
 if a[10]!=b[10]:out.append('terrain_result')
 if a[14]!=b[14]:
  if a[10]==b[10]==MISS:
   linked=all(u[9]&0x40000000 and u[14]==u[12] for u in (a,b))
   out.append('miss_bound_city_echo' if linked else 'miss_bound_unknown')
  elif a[10]>>30==b[10]>>30==1:out.append('terrain_t')
  else:out.append('return_word_state_changed')
 return tuple(out)
def event(a,b):
 f=mask(a,b)
 if not f:return 'words-equal' if a[0]>>31 else 'outside-observed-branch'
 tags=[]
 for k,i,j in [('first',8,11),('ordered',9,12),('terrain',10,14)]:
  a0,b0=(u[i]&0x3fffffff for u in (a,b))
  if a0 and b0 and a0!=b0:tags.append(k+('_tie' if a[j]==b[j] else '_different_t'))
 if ('first_id' in f or 'first_t' in f) and a[9]==b[9] and a[12]==b[12] and a[9]&0x3fffffff:
  tags.append('selected_equal')
 if a[8] and b[8] and a[1:8]==b[1:8]:tags.append('same_city_ray')
 return '+'.join(f)+('|'+'+'.join(tags) if tags else '')
""")
sect('def details2(', 'def entry(',"""def details2(u,v,relation):
 assert relation in ('WW','CC','WC','CW')
 if relation=='WW':field='+'.join(mask(u,v));why=event(u,v)
 else:
  field='surface' if (u[0]^v[0])&0x7fffffff else ''
  why=('C-control'if relation=='CC'else'cross-mode')+('|surface'if field else'|surface-equal')
 def flag(x,m):return x[0]>>31 if m=='W'else''
 def queried(x,m):return int(x[8]!=0)if m=='W'else''
 return dict(fields=field,diagnostic=why,glassL=flag(u,relation[0]),glassR=flag(v,relation[1]),
             rayL=queried(u,relation[0]),rayR=queried(v,relation[1]),before=hexlog(u),after=hexlog(v))
""")
put("branch=both and i[0][-1]=='W'","relation=i[0][-1]+j[0][-1]")
put("rec=details2(l,r,branch)","rec=details2(l,r,relation)\n   assert bool(rec['fields'])==delta_trace[y,x]")
sect(' for idx,why in enumerate(', ' assert diff(0xff',""" def invalid(label,x,mode='W'):
  try:check(x,mode)
  except AssertionError:negative.append(dict(field=label,value=0,result='rejected'));return
  raise AssertionError((label,x))
 def vec(x,**e):
  y=x.copy()
  for k,v in e.items():y[int(k[1:])]=v
  return y
 def case(name,x,y,fields,extras=()):
  check(x);check(y)
  z=event(x,y)
  assert z==event(y,x)and set(mask(x,y))==set(fields.split('+'))and z.split('|')[0]=='+'.join(mask(x,y)),(name,z)
  assert all(t in z.split('|')[-1].split('+') for t in extras)
  negative.append(dict(field=name,value=len(fields.split('+')),result=z))
 for label,x in [('page23',vec(u,w0=(23<<19)|(1<<31)|(32<<24))),('mat64',vec(u,w0=(1<<19)|(1<<31)|(64<<24))),
   ('no-city', [u[0]]+[0]*7+[0,0,0x40000001,0,0,0,bits(7)]),('up',vec(miss,w6=bits(1.),w7=0)),
   ('t-under',vec(miss,w14=bits(5.99))),('t-not-finite',vec(miss,w14=bits(float('inf')))),('t-miss-six',vec(miss,w10=MISS,w14=bits(6.))),
   ('t-miss-city',vec(u,w10=MISS,w11=bits(7),w12=bits(7),w14=bits(8))),('t-too-far',vec(miss,w14=bits(12601))),
   ('t-too-far-city',vec(u,w10=0x40000001,w11=bits(7),w12=bits(7),w14=bits(7.01)))]:invalid(label,x)
 invalid('C-glass',[u[0]]+[0]*14,'C')
 check([(64<<24)|(1<<19)]+[0]*14)
 for idx,why in enumerate(['surface','bound','originX','originY','originZ','dirX','dirY','dirZ','first_id','ordered_id','terrain_result','first_t','ordered_t','illum','terrain_t','branch','accepted']):
  z=miss if idx==14 else u
  v=z.copy();v[idx if idx<15 else 0 if idx==15 else 9]^=1 if idx<15 else 1<<31 if idx==15 else 1<<30
  assert mask(z,v)==mask(v,z)==(why,)
  negative.append(dict(field=idx,value=0,result=why))
 m=vec(miss,w10=MISS,w14=bits(12600))
 case('miss-bound',m,vec(m,w14=bits(2000)),'miss_bound_unknown')
 m=vec(u,w10=MISS,w11=bits(10),w12=bits(10),w14=bits(10))
 case('echo',m,vec(m,w11=bits(11),w12=bits(11),w14=bits(11)),'first_t+ordered_t+miss_bound_city_echo')
 case('chosen',u,vec(u,w8=24,w13=bits(.25)),'first_id+illum',['first_tie','selected_equal','same_city_ray'])
 case('tie',u,vec(u,w9=u[9]-1),'ordered_id',['ordered_tie'])
 case('shift',u,vec(u,w9=u[9]-1,w12=bits(4.999)),'ordered_id+ordered_t',['ordered_different_t'])
 case('both',u,vec(u,w8=24,w9=u[9]-1,w13=bits(.25)),'first_id+ordered_id+illum',['first_tie','ordered_tie'])
 m=vec(u,w10=0x40000001,w11=bits(10),w12=bits(10),w14=bits(7))
 case('terrain',m,vec(m,w8=24,w13=bits(.25),w14=bits(8.)),'illum+first_id+terrain_t',['selected_equal'])
 case('overall',m,vec(m,w8=24,w9=u[9]-1,w13=bits(.25),w14=bits(8.)),'illum+first_id+ordered_id+terrain_t')
 case('terrain-tie',m,vec(m,w10=m[10]+1),'terrain_result',['terrain_tie'])
 case('state',miss,vec(miss,w10=MISS,w14=bits(12600)),'terrain_result+return_word_state_changed')
 assert event(u,u)=='words-equal'and event([0]*15,[0]*15)=='outside-observed-branch'
""")
sect("  assert groups=={'visible'",' finally:',"""  assert groups=={'visible':{'illum+first_id|first_tie+selected_equal+same_city_ray':1,'words-equal':1,'branch|same_city_ray':1},'invisible':{'first_id|first_tie+selected_equal+same_city_ray':1}},groups
  assert (r['main'],r['trace_difference'],r['main_overlap'],r['only_color'],r['only_aux'])==(3,3,2,1,1)
  for relation in ('CC','WC','CW'):
   index[keys[0]]['a']=(None,0);index[keys[1]]['a']=(None,1)
   kk=[('test-'+m,0,i)for i,m in enumerate(relation)]
   for side,key in enumerate(kk):
    index[key]=index[keys[side]]
    for z in 'abcde':images[side][z].fill(0)
    images[side]['a'][0,:3,0]=u[0]&0x7fffffff if relation[side]=='C' else u[0]
   images[1]['a'][0,1,0]+=1
   groups={x:Counter()for x in ('visible','invisible')}
   r=entry(*kk,'synthetic',{}, {},groups,False)
   t='C-control'if relation=='CC'else 'cross-mode'
   assert groups=={'visible':{t+'|surface-equal':2,t+'|surface':1},'invisible':{}}
   assert r['receiver_difference']==r['main_overlap']==1
   negative.append(dict(field=relation,value=3,result='entry-checked'))
   for key in kk:
    if key not in keys:index.pop(key)
""")
put("out=A/('observe-'+case)","out=A/('w5final-'+case)")
put("start();selftest();take(Path(__file__).resolve())","""start();selftest();take(Path(__file__).resolve())
 assert case in ('main','repeat')
 old=take(A/('observe-'+case)/'inputs.sha256',{'main':'a60bf0688f07a34bd3d9759127d9c3a0f1f220033815a952ab671ea9a19ff4b6','repeat':'966ccbfef62daaca60d9d437a9ea3d5a0a63709908d77bd6df7a20548dffe064'}[case]).decode().splitlines()
 expected_pins={line[66:]:line[:64] for line in old}
 assert len(expected_pins)==len(old)
 take(D/'tools/watch2/measure.py',expected_pins['tools/watch2/measure.py'])""")
put(" seq=defaultdict(list)",""" assert all(pins[k]==h for k,h in expected_pins.items())
 assert set(pins)-set(expected_pins)=={'tools/w5final/measure.py','analysis/observe-'+case+'/inputs.sha256'}
 seq=defaultdict(list)""")
(P/'measure.py').write_text(s)

