import check as x, re
s=(x.B/'hardware.metal').read_text()
c=x.c
split=x.patch.transform(s,"split")
on=x.patch.transform(s)
def repl(a,n,b):return c._edit(a,c._func(a,n),b)
orig=c._func(split,'f4Slopes')
rock=c._func(split,'crags')
def test(name,near=orig,crags=rock):
 o=repl(repl(on,'crags',crags),'f4Slopes',near)
 b=x.host(s,split,o,x.patch.transform_pair(s),x.patch.transform_serial(s),x.glass_patch.transform(s))
 x.fixture(b,name,True)
def reads(near,ids):
 for i in ids:
  line=next(s for s in c._func(on,'f4Slopes').splitlines() if f' {i} = ' in s)
  if i=='_e1315':
   weight=next(s for s in c._func(on,'f4Slopes').splitlines() if ' f4OutcropWeight = ' in s)
   term=weight.split(' = ')[1][:-1]
   near=near.replace(term,'f4OutcropWeight')
   line=weight+'\n'+line
  prev=next(s for s in near.splitlines() if f' {i} = ' in s)
  near=near.replace(prev,line)
 return near
r=rock
for i in ('_e82','_e110'):
 r=x.patch._guard(c,r,i,'(1.0 - metal::smoothstep(0.7, 6.0, foot)) != 0.0')
if __name__=='__main__':
 test('crags-gate',crags=r)
 test('fbm',reads(orig,['_e1204']))
 test('grove',reads(orig,['_e1254','_e1289','_e1293']))
 test('outcrop',reads(orig,['_e1315']))
 test('near',reads(orig,['_e1204','_e1254','_e1289','_e1293','_e1315']))
