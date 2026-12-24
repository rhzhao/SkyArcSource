import struct,itertools,collections
def f(x):return struct.unpack('f',struct.pack('f',x))[0]
def adj(x,n):return struct.unpack('I',struct.pack('f',x))[0]+n
def ulp(x,n):return struct.unpack('f',struct.pack('I',adj(x,n)))[0]
L=1150.
K=f(f(.84)*L)
def weight(a,b,d):
 t=min(1.,max(0.,f(f(d-a)/f(b-a))))
 return f(1.-f(f(t*t)*f(3.-f(2.*t))))
def visibility(d,t):
 return f(1.-f(f(f(.94)*weight(K,L,t))*weight(2250.,3250.,d)))
print('K',K)
for x in (K,L,2250.,3250.):
 for i in (-512,-1,0,1):
  y=ulp(x,i)
  print(x,i,y, (weight(K,L,y),visibility(0,y)) if x<=L else (weight(2250.,3250.,y),visibility(y,1.)))
def evaluate(d,hits,mode,c):
 c['calls']+=1
 if d>3250.:return 1.
 if mode=='eq' and d==3250. or mode=='zero' and weight(2250.,3250.,d)==0. or mode=='cut' and d>=2250.:return 1.
 c['any']+=1
 h=[a for a in hits if a<=(K if mode=='short' else L)]
 if not h:return 1.
 t=h[0]
 if t>K and mode!='first':
  c['closest']+=1
  t=min(h)
 return visibility(d,t)
ds=[0.,2200.,2250.,2750.,3249.,3251.]+[ulp(3250.,-i) for i in range(1025)]
rays=[(),(1.,),(K,),(ulp(K,1),),(1000.,),(1058.,),(1149.,),(L,),(1149.,1.),(1100.,1000.)]
for mode in ('B','eq','zero','short','first','cut','global'):
 c=collections.Counter()
 for d,h in itertools.product(ds,rays):
  # Closest per light on every invocation, even if distance makes result neutral.
  sun=visibility(d,min(h,default=L))
  got=evaluate(d,h,mode,c)
  c['sun_errors']+=int(sun!=got)
  for index,(power,occluders) in enumerate(((.25 if d<3250. else .75,(9.,) if d<2250. else ()),(.75 if d==2750. else 0.,()),(1.,(4.,) if len(h)>1 else ()))):
   local=power*(.25 if min(occluders,default=99.)<24. else 1.)
   c['other_queries']+=1
   actual=0. if mode=='global' and got<.5 else power*(.25 if any(t<24. for t in occluders) else 1.)
   c['other_errors']+=int(actual!=local)
 print(mode,dict(c),'forced_closest_all_lights',4*c['calls'])
 if mode in ('B','eq','zero'):assert not c['sun_errors'] and not c['other_errors']
 else:assert c['sun_errors'] or c['other_errors']
for t in ((1058.,),(1149.,1.)):
 print(t,[(mode,evaluate(0.,t,mode,collections.Counter())) for mode in ('B','short','first')])
# Offscreen tall blocker enters and leaves the segment. Reject delayed generation even after undo.
rev=0
stale=wrong=0
for event,h in [('empty',()),('add',(1058.,)),('move',(1149.,1.)),('remove',()),('undo',(1149.,1.))]:
 rev+=1
 correct=visibility(0.,min(h,default=L))
 result=evaluate(0.,h,'zero',collections.Counter())
 assert correct==result
 if rev>1:
  stale+=int(job[0]!=rev)
  wrong+=int(job[1]!=correct)
 job=(rev,result)
 print(event,job)
print('stale_rejected',stale,'unguarded_errors',wrong)
