from pathlib import Path
import runpy,hashlib,json
from unittest.mock import patch
p=Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/phone217/src217/platform/Apple/duo-nora.py')
assert hashlib.sha256(p.read_bytes()).hexdigest()=='d2e61eedc71e6cf48360ed87539e8c78ac81bfd9a45a3f5fb2dc95e209642006'
validate=runpy.run_path(str(p))['validate']
def probe(index=None,field=None,value=None):
    flight,trace=[],[]
    for j in range(-60,630):
        t=j/30
        id=f'{1+sum(2*j>=k for k in (414,693,933)):02}'
        s=100+t+1.2*(j>=467)
        flight.append(dict(id=id,t=str(t),scene='Nora-'+id,low_power='0',interrupted='0',weather='0',mist_test='0',full_mirror='0',status='4',quality='1',fx='1',rt='1',period='1',w=1536,h=1081,out_w=2853,out_h=2007,present_s=str(s),gpu_start_s=s-.02,gpu_end_s=s-.01,encode_ms=.1,thermal=0,uploads=0,charged_bytes=0,planar=1,streaming=0,skips=0))
        trace.append(dict(id=id,t=str(t),serial=j+61,gear=0,shot=0,aircraft='Arc07',throttle=.57))
    if field:flight[index+60][field]=value
    with patch.object(Path,'read_text',return_value=json.dumps(dict(mode='nora',period=1,build=217))),patch.dict(validate.__globals__,read=lambda path:flight if path.name=='flight.csv' else trace):
        return validate(Path('.'))
r=probe()
for name,x in [('all',r['all']),('transition',r['transition']),*r['sections'].items()]:
    print(name,x['worst_second'],x['longest_ms'])
assert r['all']['worst_second']['frames']==0 and r['transition']['worst_second']['frames']==0
for key,values in [('present_s',['',0,'nan','inf',100+466/30]),('gpu_start_s',['',0,'nan']),('gpu_end_s',['',0,'nan','inf'])]:
    for v in values:
        try:probe(467,key,v)
        except ValueError as e:print(key,repr(v),'reject',e)
        else:print(key,repr(v),'ACCEPT')
for v in ['',0,'nan']:
    try: print('lead',repr(v),'ACCEPT missing',probe(-1,'present_s',v)['lead_missing'])
    except ValueError as e: print('lead',repr(v),'reject',e)
