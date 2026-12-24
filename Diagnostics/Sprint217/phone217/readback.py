from pathlib import Path
import json,os,sys,hashlib
p=Path(__file__).resolve().parent
def confirm(path,build,ver):
 j=json.loads(path.read_text())
 assert j['info']['outcome']=='success'
 r=j['result']
 assert int(len(r['apps']))==1
 a=r['apps'][0]
 assert (a['bundleIdentifier'],a['bundleVersion'],a['version'])==('org.skyarc.flightlab',build,ver)
 assert r['deviceIdentifier']
 print(path.name,a['bundleIdentifier'],ver,build)
 return r['deviceIdentifier']
d=confirm(Path(os.environ['F'])/'final.json','216','0.10.29')
assert confirm(p/'before.json','216','0.10.29')==d
for n in sys.argv[1:]:assert confirm(p/(n+'.json'),'217','0.10.30')==d
print('Same Duo confirmed.')
