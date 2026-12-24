"""Each case calls the same parser as read.py on isolated bytes. Original data is never edited."""
from read import *
def test(out):
 assert re.fullmatch('[a-z][a-z0-9_-]{2,34}',out)
 root=D/'analysis'/out
 assert root.parent.resolve()==root.parent
 root.mkdir()
 ref=Reference();tests=[]
 for group,(arms,perms) in rect.items():
  for ix,block in enumerate(perms):
   for slot,letter in enumerate(block,1):
    a=arms[ord(letter)-65];name=group+chr(97+ix)+'-'+a.lower()
    orig=getrun(name)
    def check(f):
     return parse(ref,group,name,a,slot,f)
    data,pix=check(orig)
    assert len(data)==len(pix)==5
    def negate(kind,key,blob):
     edited=orig.copy()
     if blob is None:del edited[key]
     else:
      assert blob!=edited[key]
      edited[key]=blob
     try:check(edited)
     except (AssertionError,KeyError,ValueError,StopIteration):
      tests.append(dict(sample=name,fault=kind,field=key,result='rejected'));return
     raise RuntimeError((name,kind,key,'not caught'))
    log=orig['log']
    if a=='F':
     negate('F-with-extra-library','log',log+b'\nLAB_LINK,P1B,2,not-from-baseline,n01_facade_fs,FC,231:bool:true\n')
    else:
     line=next(l for l in log.splitlines()if b'LAB_LINK,'in l)
     for kind,rep in [('missing-link',b''),('duplicate-link',line+b'\n'+line),('wrong-hash',line.replace(ref.shader[group,a].encode(),b'f'*64)),('wrong-constant',line.replace(b'231:bool:true',b'231:bool:false')if a=='FC'else line.replace(b',none',b',231:bool:true')),('wrong-arm',line.replace((','+a+',').encode(),b',Other,'))]:
      negate(kind,'log',log.replace(line,rep,1))
    p19=next(l for l in log.splitlines() if b'LAB_ROUTE,19,'in l)
    for kind,rep in [('skip-page',b''),('bad-31',p19.replace(b',192,',b',191,')),('flip-selection',p19[:-1]+(b'0'if p19[-1:]==b'1'else b'1')),('repeat-page',p19+b'\n'+p19),('bad-crc',p19.replace(b',2955122691,',b',92,'))]:
     negate(kind,'log',log.replace(p19,rep,1))
    if group=='gl3':
     negate('missing-label','EXPERIMENT.txt',None)
     negate('wrong-label','EXPERIMENT.txt',orig['EXPERIMENT.txt'].replace(b'route ',b'route F/FXX'))
    def replace(field,i,value,name):
     arr=orig[field].decode().splitlines()
     idx=arr[0].split(',').index(i);line=arr[1].split(',')
     assert line[idx]!=value
     line[idx]=value
     arr[1]=','.join(line)
     negate(name,field,('\n'.join(arr)+'\n').encode())
    for k,w in [('mode','bad'),('library','3'),('rep','1'),('role','read'),('pages','21'),('shader','f'*64),('active_draws','x'),('switches','7')]:
     replace('routes.csv',k,w,'route-'+k)
    for k,w in [('alternate','01'),('rep','0'),('index_bytes','2'),('first_index','3')]:
     replace('draws.csv',k,w,'drawing-'+k)
    for k,w in [('origin','A'),('rt','True'),('eye_z','1.00000000'),('uploads','7'),('cpu_ms','NaN')]:
     replace('observed.csv',k,w,'observed-'+k)
    negate('extra-column','routes.csv',orig['routes.csv'].replace(b'pages,',b'pages,pages,'))
    key='211-0001.bgra'
    negate('short-image',key,orig[key][:-4])
    # A byte alteration is a measured signed pixel change, not a parse exception.
    for off,chan in enumerate([2,1,0,3]):
     m=orig.copy();u=bytearray(m[key]);p=(39*1536+17)*4+off;old=u[p];u[p]^=1
     m[key]=bytes(u)
     frames,now=check(m);diff=delta(pix[211],now[211])
     assert frames[0]['image']!=data[0]['image'] and frames[0]['image']!=pins['maclab/'+name+'/'+key]
     assert diff=={(17,39):tuple((u[p]-old)if c==chan else 0 for c in range(4))}
     assert not verdict(ref,group,211,diff).get('discovery_hit',False)
     tests.append(dict(sample=name,fault='change-'+'RGBA'[chan],field=key,result='signed difference and hash caught'))
 for s in points:
  assert verdict(ref,'r3',s,{})=={'discovery_hit':0}
  assert verdict(ref,'r3',s,ref.discovery[s])=={'discovery_hit':int(s in [211,325,565])}
  assert not verdict(ref,'gl3',s,ref.discovery[s])
 store(root/'controls.csv',tests)
 print(collections.Counter(q['result']for q in tests),len(tests))
if __name__=='__main__':test(sys.argv[1])

