"""Only Build 218 from the signed-package receipt. One app process per pass."""
from device import *
from checks import table,sha,images,view
from types import SimpleNamespace
import time,fcntl
nora=runpy.run_path(str(AP/'duo-nora.py'))
old=runpy.run_path(str(AP/'duo-flight.py'))
x=(AP/'duo-flight.py').read_text()
assert x.count("'--quality', '1', '--duo', opts.mode, '--run', run]")==1
x=x.replace("'--quality', '1', '--duo', opts.mode, '--run', run]", "'--quality', str(opts.q), '--duo', opts.mode, '--run', run,'--experiment218',opts.arm]")
driver=dict(__name__='captured218',__file__=str(AP/'duo-flight.py'))
exec(compile(x,str(AP/'duo-flight.py'),'exec'),driver)

def check_temperature(rows=(),label=None):
 stop=P/'CRITICAL'
 if not stop.exists():
  if label is not None:
   events=[r for r in rows if int(r['thermal'])>=3]
   if events:write(stop,dict(label=label,at=time.time(),first=events[0]['t'],observations=len(events)))
  else:
   for f in (P/'runs').glob('*/complete.json'):
    m=json.loads(f.read_text())
    if max(m['thermal'])>=3:
     write(stop,dict(label=f.parent.name,at=time.time(),complete=sha(f)))
     break
 if stop.exists():raise RuntimeError('Device critical thermal event. Stop all experiments.')

def run(label,mode,p,arm='A',q=1,shot=None):
 check_temperature()
 assert (P/'receipt.json').exists() and json.loads((P/'receipt.json').read_text())['verified']
 assert re.fullmatch('[a-zA-Z0-9]{1,24}',label)
 assert arm in ('A','B','C','SEA','M03','BC')
 assert mode in ('nora-photos','nora','photos','nora-stages','stages','timing','city','shock')
 assert p in range(4)and q in [1,2]
 normal=mode.startswith('nora')
 assert not normal or p in [0,1] and shot is None
 if arm in ('C','BC'):
  receipt=json.loads((P/'receipt.json').read_text())
  assert receipt['manifest']==sha(P/'rc2.sha256') and 'Count conservative candidates only' in (P/'src218/graphics/src/apple/scene.rs').read_text()
  if (P/'NO_C_SKIPPING').exists():raise RuntimeError('C/BC isolated after Mac prototype failed image equivalence')
  assert 'batches,candidates,tris,candidate_tris' in (P/'src218/graphics/src/apple/trial.rs').read_text()
 if arm in ('M03','B','BC') and mode!='nora-photos':raise RuntimeError('Terrain differs from original 218. Restrict to still-image attribution.')
 if p==3 and q==1 and arm in ('M03','B','BC'):raise RuntimeError('Night fallback unidentifiable for terrain experiments')
 if arm in ('B','SEA','BC') and (P/'NO_SEA').exists() or arm in ('C','BC') and (P/'NO_C').exists() or arm in ('B','M03','BC') and (P/'NO_M03').exists():raise RuntimeError('candidate quarantined')
 group=P/'runs'
 if (group/label).exists():raise RuntimeError('Duplicate run label: '+label)
 dev,u=confirm()
 stamp=datetime.datetime.now().astimezone()
 name=f'D218-{label}-'+stamp.strftime('%m%d%H%M%S')+'-'+os.urandom(2).hex()
 d=group/label; d.mkdir(exist_ok=False,parents=True)
 opts=SimpleNamespace(photo_weather=0,full_mirror=False,mist_test=None,period=p,mode=mode,q=q,arm=arm,shot=shot)
 ids=nora['LABELS'] if normal else old['expected'](mode,p,shot)
 meta=dict(run=name,start=time.time(),build=218,ids=ids,arm=arm,mode=mode,period=p,weather=0,quality=q,model='Arc07',container=label,
           driver=digest(x.encode()),validator=sha(AP/('duo-nora.py'if normal else 'duo-flight.py')),receipt=sha(P/'receipt.json'))
 write(d/'run.json',meta)
 print(stamp.strftime('%H:%M:%S'),label,arm,mode,p,q,shot or '',flush=True)
 driver['record'](dev,d,name,opts)
 assert confirm()==(dev,u)
 log=(d/'launch.log').read_text()
 assert 'Duo218 arm='+arm+' ' in log and 'Duo aircraft=Arc07' in log
 out=d/'data'
 check_temperature(table(out/'flight.csv'),label)
 summary=view(out,arm,q,690 if mode in ('nora-stages','nora-photos')else None,p,mode)
 assert list(summary['size'])==([1536,1081,2853,2007] if q==1 else [2853,2007,2853,2007]),summary
 if q==1:
  m=nora['validate'](d)if normal else dict(rows=old['validate'](out,mode,ids))
 else:
  m=quality2(d,opts,ids)
 write(d/'metrics.json',m)
 rows=table(out/'flight.csv')
 stats=[x for x in rows if float(x['t'])>=0]
 summary.update(thermal=sorted({int(r['thermal']) for r in stats}),peak=max(int(r['allocated_bytes']) for r in rows),at=datetime.datetime.now().astimezone().isoformat(),elapsed=time.time()-meta['start'],hashes={str(f.relative_to(d)):sha(f) for f in sorted(d.rglob('*'))if f.is_file()})
 write(d/'complete.json',summary)
 print('checked',label,summary['thermal'],summary['libs'],summary['rows'],'fps',m.get('all',{}).get('fps'), 'planar',summary['planar'],'hidden',summary['hidden_sea'],'observe_only',summary['candidates'],flush=True)
 if max(summary['thermal'])>=2:
  print('thermal pause after valid run',flush=True)
  return summary
 return summary
def quality2(d,opts,ids):
 if opts.mode.startswith('nora'):
  text=(AP/'duo-nora.py').read_text()
  a="any(r[k] != '1' for k in ['quality','fx','rt'])"
  assert text.count(a)==1
  text=text.replace(a,"(r['quality'],r['fx'],r['rt'])!=('2','0','1')")
  q2=dict(__name__='nativeDuo',__file__=str(AP/'duo-nora.py'))
  exec(compile(text,str(AP/'duo-nora.py'),'exec'),q2)
  return q2['validate'](d)
 text=(AP/'duo-flight.py').read_text()
 a="any(r[k] != '1' for k in ('quality', 'rt', 'fx'))"
 assert text.count(a)==1
 text=text.replace(a,"(r['quality'],r['fx'],r['rt'])!=('2','0','1')")
 q2=dict(__name__='nativeDuo',__file__=str(AP/'duo-flight.py'))
 exec(compile(text,str(AP/'duo-flight.py'),'exec'),q2)
 return dict(rows=q2['validate'](d/'data',opts.mode,ids))
def park():
 # Return to an ordinary launch. No diagnostic switch persists or writes preferences.
 dev,_=confirm()
 subprocess.run(['xcrun','devicectl','device','process','launch','--device',dev,'--terminate-existing','--quiet','--timeout','15',B],check=True,stdout=subprocess.DEVNULL)
 print('normal launch',datetime.datetime.now().astimezone().isoformat(),flush=True)
def collect(args):
 assert os.environ.get('SERIAL_DUO218')=='1'
 assert (P/'receipt.json').exists()
 with (P/'phone.lock').open('a') as fp:
  fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
  try:
   for s in args:
    if s=='normal':continue
    parts=s.split(':')
    if parts[0]=='wait':
     time.sleep(int(parts[1]));continue
    label,mode,p,arm,q=parts[:5]
    row=run(label,mode,int(p),arm,int(q),int(parts[5]) if len(parts)>5 else None)
    if max(row['thermal'])>1:
     print('cooling buffer after serious thermal state',flush=True)
     time.sleep(75)
  finally:
   park()
if __name__=='__main__':collect(sys.argv[1:])
