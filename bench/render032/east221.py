"""Keep all five numbered poses and 29 extra positions. Per-pose diagnosis only, no acceptance."""
from common import *
root=D/'images/b221/m5east'
src=D/'jobs/MSL/R3/M5'
sys.path.insert(0,str(src))
import gi220 as m
def collect(name):
 out=root.parent/slug(name)
 out.mkdir()
 table=m.wire.prove(m.A1,m.wire.family(variant='GC3'))
 info={'package':sha(D/'device/build-221/receipt.json'),'review_only':True,'approval':False,'decoder':{f.name:sha(f) for f in src.glob('*.py')},'host':sha(Path(__file__)),'periods':{}}
 records=[]
 for p,ctl in [(0,'02-GP-d0q1'),(1,'01-GP-d1q1')]:
  paths=[D/'frames/b221/images'/('ep'+k.replace('-',''))/ctl for k in m.PLANES]
  seen=set()
  runs=[m.run(f,key,m.NORA,True,seen,'GC3')for f,key in zip(paths,m.PLANES)]
  require(len({r['dir'] for r in runs})==len({r['run'] for r in runs})==4 and all(r['identity']==runs[0]['identity']for r in runs),'capture mismatch')
  g1=load(root/ctl/'pair-east.json')
  require([v['serial']for v in g1]==list(range(550,580)),'G1 inventory')
  group=load(root/ctl/'m5/report.json')
  pp=info['periods'][p]=dict(formal_status=group['status'],reason=group.get('error'),g1=sha(root/ctl/'pair-east.json'),source=[r['export']for r in runs],ledger={})
  for shot in m.NORA+m.EAST:
   data=[m.read_frame(r,shot,table) for r in runs]
   hh=[x[1] for x in data]; meta=hh[0]
   keys='w h serial shot period t library resources quality streaming planar town inputs_sha256 trace_generation camera nora content recorded_epoch'.split()
   issues=[k for k in keys if any(v[k]!=meta[k] for v in hh)]
   issues.extend(k for k in ['run','library_sha256','town_sha256']if len({v[k]for v in hh})!=4)
   serial=meta['serial'];east=550<=serial<580
   r=dict(period=p,shot=shot,serial=serial,east=east,streaming='|'.join(str(h['streaming'])for h in hh),mismatch='|'.join(issues),winner='',primitive='',distance_f32='',material_f32='',pixels='',hits='',city='',terrain='',planes='|'.join(f['run']for f in hh))
   if not issues:
    v=m.compare([x[0]for x in data],out,shot,None,None,None,'GC3',meta['limits'])
    hist=v['histogram']['A']
    r.update(v['fields'],pixels=v['pixels'],hits=sum(hist[2:]),city=hist[5],terrain=hist[6])
    if east:
     block=g1[serial-550]
     require(meta['inputs_sha256']==block['inputs_sha256'] and r['hits']==block['winners']and block['runs']==[f['run']for f in hh] and list(block['pixels'].values())==hist,'G1/M5 discrepancy')
   pp['ledger'][shot]=[dict(crc32=h['payload_crc32'],inputs=h['inputs_sha256'],data=sha(Path(t['dir'])/(shot+'.gp219')))for t,h in zip(runs,hh)]
   records.append(r)
  for t in runs:
   require(all(sha(Path(t['dir']).parent/k)==h for k,h in t['export'].items()),'changed export')
   require(all(sha(Path(t['dir'])/k)==h for k,h in t['files'].items()),'changed plane')
  flag=[r for r in records if r['period']==p and r['mismatch']]
  series=[r for r in records if r['period']==p and r['east']]
  require({r['serial'] for r in series}==set(range(550,580)) and len(series)==30,'missing east')
  pp.update(east_rows=len(series),east_hits=sum(r['hits'] for r in series if not r['mismatch']),east_diffs=sum(r['pixels'] for r in series if not r['mismatch']),unmatched=[(r['shot'],r['mismatch'])for r in flag])
  print(p,pp['east_hits'],pp['east_diffs'],pp['unmatched'],flush=True)
 require(len(records)==68,'coverage')
 output(out/'poses.csv',sorted(records,key=lambda r:(r['period'],r['serial'])))
 put(out/'audit.json',dict(info,result=sha(out/'poses.csv')))
if __name__=='__main__':collect(sys.argv[1])
