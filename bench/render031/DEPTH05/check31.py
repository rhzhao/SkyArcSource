from pathlib import Path
import csv,sys,re
path=Path(sys.argv[1])
log=(path/'log').read_text()
assert (path/'ok').exists() and not any(x in log for x in ['DEPTH05 MISJUDGE','DEPTH05 FALLBACK','poisoned true'])
mode=sys.argv[2].split('+')[0]
if mode!='off':
 m=re.search(r'DEPTH05 summary mode (\S+).*',log);assert m and m[1]==mode and 'errors 0' in m[0] and 'fallbacks 0' in m[0]and 'unsubmitted 0' in m[0],path
 v=list(csv.DictReader(next(path.glob('depth05-frames-*.csv')).open()))
 f=[x for x in v if x['measured']=='1']
 assert len(f)==690 and [int(x['frame'])for x in f]==list(range(690))
 assert all(x['mode']==mode and x['poisoned']=='0' and not x['fallback']for x in f)
 if mode=='observe':
  assert all(sum(int(x[k])for k in ('misjudged','unverified','check_bad','check_drift'))==0 for x in f)
  assert sum(int(x['probes'])for x in f)==sum(int(x['entries'])for x in f)>0
  assert sum(int(x['check_terrain_px'])for x in f)>0
 print(path.name,m[0][:300])
