"""Scope-limited device attestation. Only read the frozen local evidence for offline checks."""
from checks import sha,table
from pathlib import Path
import os,re,json,sys,plistlib
if not __debug__:raise RuntimeError('Checks may not be optimized out')
P=Path(os.environ['U']); AP=Path(os.environ['S'])/'platform/Apple'
def load(p):
 return json.loads(p.read_text())
def receipt():
 x=load(P/'receipt.json');before=load(P/'before.json')
 assert (x['verified'],x['previous'],x['signed_build'],x['rc'],x['bundle'])==(True,'217','218',0,'org.skyarc.flightlab')
 assert before['bundle']==x['bundle'] and before['build']=='217'
 stamp=x['stamp']
 assert re.fullmatch('rc2-[0-9]{10}',stamp)
 for key,f in [('installer',AP/'install-duo.py'),('before',P/f'pre-{stamp}.json'),('after',P/'installed.json'),('install',P/f'install-{stamp}.txt'),('manifest',P/'rc2.sha256'),('input_exe',P/'build/iPhoneOS/SkyArc Apple.app/SkyArcApple')]:
  assert x[key]==sha(f),(key,'changed')
 pre=load(P/('pre-'+stamp+'.json'));after=load(P/'installed.json')
 assert before['duo']==pre['duo']==after['duo']
 for j,k,v in [(pre,'217','0.10.30'),(after,'218','0.10.31')]:
  assert j['app']==dict(bundleIdentifier=x['bundle'],bundleVersion=k,version=v) and j['transport']=='wired'
 assert pre['at']<after['at']
 s=(P/('install-'+stamp+'.txt')).read_text()
 assert '217 → 218' in s and '开发签名，准备更新到 218' in s
 assert re.findall('^Signed executable SHA256 ([a-f0-9]{64})$',s,re.M)==[x['signed_exe']]
 ok=load(P/'rc2.valid')
 assert ok['binary']==x['input_exe'] and ok['manifest']==x['manifest'] and ok['shots']==sha(P/'rc2-macgate.json')
 info=P/'build/iPhoneOS/SkyArc Apple.app/Info.plist'
 assert sha(info)==ok['info']
 app=plistlib.loads(info.read_bytes())
 assert [app[k] for k in ('CFBundleIdentifier','CFBundleVersion','CFBundleShortVersionString','CFBundleSupportedPlatforms')]==[x['bundle']+'.apple','218','0.10.31',['iPhoneOS']]
 return dict(previous=pre['app'],installed=after['app'],readback=after['at'],transport=after['transport'],same_device=True,
   receipt=sha(P/'receipt.json'),manifest=x['manifest'],input_exe=x['input_exe'],signed_exe=x['signed_exe'],installer=x['installer'],installed_record=x['after'])
def tour_ok(path):
 s=path.read_text(errors='replace')
 assert 'Duo218 arm=' not in s and 'Apple tour complete' in s
 assert [int(i) for i in re.findall(r'Apple tour (\d+) ',s)]==list(range(35))
 frames=[l for l in s.splitlines()if l.startswith('Apple frame')]
 assert len(frames)>=35 and all('status=Completed' in l for l in frames) and 'status=Completed' in s.split('Apple tour complete')[-1]
 jets=re.findall(r'SkyArc selected aircraft=(\w+)',s)
 assert jets==['Arc07','Arc49','Arc49','Quad','Arc07']
 s2=s.split('SkyArc selected aircraft=')[1:]
 assert len(s2)==5 and all('rt=true' in r.split('Apple tour complete')[0] for r in s2)
 assert not any(q in s for q in ('panicked at','Metal command error','status=Error','EXC_BAD_ACCESS'))
 return dict(steps=35,frames=len(frames),rt=sum('rt=true'in x for x in frames),models=jets,hash=sha(path))
if __name__=='__main__':
 a=receipt()
 a['mac_tour']=tour_ok(P/'mac-rc2tour/run.log')
 for f in P.glob('tour*/complete.json'):
  k=load(f);v=tour_ok(f.parent/'tour.log')
  assert k['receipt']==a['receipt'] and v==k['tour'] and k['park']
  a['duo_tour']=v
 if (P/'finalcheck.json').exists():
  j=load(P/'finalcheck.json')
  assert j['duo']==load(P/'installed.json')['duo'] and j['app']==a['installed']
  a['final']=j['at']
 dst=Path(os.environ['R'])/'Evidence/Verification218.json';dst.parent.mkdir(parents=True,exist_ok=True)
 dst.write_text(json.dumps(a,indent=2,ensure_ascii=False)+'\n')
 print(a['readback'],a['signed_exe'],a.get('duo_tour',{}).get('frames'))
