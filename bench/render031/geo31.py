"""End-to-end checks for the GEO05 audit run. This grants a *bench* skip
ticket only for the exact static geometry, segment size, grouping, direction
and executable used in a completed hardware and vertex audit. No dynamic
publication is allowed by this file."""
from data31 import *
import re,sys,time
def one(p,seg=2048,gap=1024,desktop=False):
 log=(p/'log').read_text()
 m=json.loads((p/'run.json').read_text());e=m.get('options',m.get('env'))
 mtag=f'mode Observe seg {seg} group 8 mingap {gap} query true audit 0'
 assert (p/'ok').exists() and 'GEO05 MISJUDGE'not in log and 'hardware RT' in log
 assert e.get('MAC_FULL','0')==str(int(desktop))and e.get('SKYARC_GEO05')=='observe'
 assert mtag in log and 'poisoned false'in log
 summary=list(p.glob('geo05-summary-*.txt')); assert len(summary)==1
 q=summary[0].read_text().strip();assert q in log
 z=q.split(' | ')[-1].split()
 assert len(z)%2==0
 t={k:(int(x)if x.isdecimal()else x)for k,x in zip(z[::2],z[1::2])}
 assert not any(t[k]for k in 'gpu_unverified_frames unverified_probes cpu_verify_failed probe_samples misjudged in_flight tiles_stale pages_fallback audit_failed tris_skipped'.split()),t
 assert t['cpu_verify_tris']==t['tris_cand']>0 and t['poisoned']=='false'
 f=list(p.glob('geo05-frames-*.csv'));assert len(f)==1
 a=read(f[0]); assert len(a)==t['frames']
 assert [int(r['frame'])for r in a]==list(range(len(a)))
 for r in a:
  assert r['mode']=='Observe' and not any(int(r[k]) for k in 'poisoned unverified_probes verify_failed audit_failed pages_fallback tiles_stale tris_skipped'.split())
  assert int(r['tris_drawn'])==int(r['tris_orig'])>=int(r['tris_cand'])==int(r['verify_tris'])
  assert int(r['runs_cand'])==int(r['probes']) and (int(r['probes'])>0)==(int(r['tris_cand'])>0)
  assert sum(int(r['plane_'+n+'_tris']) for n in ['left','right','bottom','top','near','far'])==int(r['tris_cand'])
 for k in ['tris_orig','tris_cand','draws_orig','draws_issued','probes','verify_tris']:
  assert sum(int(x[k])for x in a)==t[('cpu_'if k=='verify_tris'else'')+k],(p,k,t)
 assert t['gpu_frames']==sum(int(x['probes'])>0 for x in a)>0
 if p.parent.name=='nora':
  assert len(a)==690
  assert len(read(p/'raw.csv'))==690
 else:
  rr=read(p/'raw.csv');assert set(int(r['id']) for r in rr)==set(range(1,57))
  assert len(a)>=4*56
 print(p.name,len(a),t['probes'],round(100*t['tris_cand']/t['tris_orig'],3),flush=True)
 rec=dict(relative=str(p.relative_to(D)),run=digest(p/'run.json'),raw=digest(p/'raw.csv'),data=digest(f[0]),log=digest(p/'log'),summary=t,exe=m.get('exe',m.get('sha256'))if 'options'in m else m['sha256'],libs=m['libs'] if 'options'in m else m['libs']['A'])
 return a,rec
def write_summary(paths,desktop,seg,gap,authorize=False):
 stats=[];records=[]
 for p in paths:
  a,record=one(p,seg,gap,desktop);records.append(record)
  if p.parent.name=='nora':
   for name,ix in W.items():
    if name in ('sample504','east9'):continue
    samples=[a[i+60]for i in ix]
    def s(k):return sum(int(v[k])for v in samples)
    m={k:s(k)for k in ('tris_orig','tris_cand','draws_orig','draws_issued','probes','verify_tris','segs_cand','box_tests','pages_fallback','tiles_stale','verify_failed')}
    stats.append(dict(trial=p.name,window=name,frames=len(samples),pct=100*m['tris_cand']/max(1,m['tris_orig']),mean_plan_us=s('plan_us')/len(samples),**m))
 suffix=f'geo{seg}_{gap}'+('_mac'if desktop else'')
 save('05-'+suffix+'-coverage.csv',stats)
 if authorize:
  assert len(records)==6 and len({r['exe'] for r in records})==1 and all(r['libs']==records[0]['libs'] for r in records)
  assert not(D/'NO_GEO_SKIP').exists()
  ticket=dict(token=suffix,exe=records[0]['exe'],libs=records[0]['libs'],records=records,desktop=bool(desktop))
  f=D/'tickets'/suffix
  if f.exists():assert json.loads(f.read_text())==ticket
  else:f.write_text(json.dumps(ticket,indent=2))
def main():
 tag,seg,gap,dsk=sys.argv[1:5]; desktop=bool(int(dsk))
 paths=[D/'nora'/f'A-{p}-{q}-time-{tag}'for p,q in ('11','01','12','02')]+[D/'survey'/f'A-A-{q}-photo-{tag}' for q in (1,2)]
 write_summary(paths,desktop,int(seg),int(gap),True)
if __name__=='__main__':main()
