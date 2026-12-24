"""Provenance cross-check. A receipt in this folder alone never implies installation."""
from dyn222 import *
import mmap
def audit(tag):
 check_parent()
 folder=D/'packages'/slug(tag)
 path=folder/'proof'
 v=load(path/'valid.json')
 old=load(P/'valid.json')
 require(v['build']==222 and v['tag']==tag and v['libs']['A1']==old['libs']['A1'] and v['libs']['bench219']==old['libs']['bench219'] and v['meter']==old['meter'],'shader or meter not the reference')
 asm=D/'work'/('mix-'+tag)
 require(sha(asm/'src.sha256')==v['source']==digest(manifest(path/'src').encode()),'receipt source mismatch')
 expected=(J/'01/R4dynB/I2/expected222.sha256')
 lookup={t.split('  ',1)[1]:t.split('  ',1)[0] for t in expected.read_text().splitlines()}
 require(set(lookup)==set(VER)|ALLOWED and all(sha(path/'src'/key)==h for key,h in lookup.items()),'not the expected diagnostic files')
 require(sha(asm/'dynamic-src.json') and load(asm/'dynamic-src.json')==fingerprint(),'diagnostic inputs changed')
 symbols={}
 for platform,app in (('iPhoneOS','ios'),('MacOSX','mac')):
  root=folder/platform/'SkyArc Apple.app'
  file=root/('SkyArcApple' if app=='ios' else 'Contents/MacOS/SkyArcApple')
  require(v[app]['exe']==sha(file) and v[app]['files']==tree(root),'changed package')
  with file.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as s:
   marks={x:s.find(x.encode())>=0 for x in ('--dynamic219','DYNPHOTO219','PUB219','DYN219','dynamic219.json','old_front','rebuild_back','--solar07')}
   require(not marks['--solar07'] and all(marks[k] for k in marks if k!='--solar07'),'diagnostic strings')
   symbols[platform]=marks
 count=[]
 for kind in ('cpu','apple-cpu'):
  text=(D/'logs'/(tag+'-'+kind+'.log')).read_text()
  matched=re.findall('test result: ok. ([0-9]+) passed; ([0-9]+) failed; ([0-9]+) ignored;',text)
  require(matched and all(int(z[1])==0 for z in matched),'cpu test flags')
  count.append(dict(log=kind,passed=sum(int(x[0])for x in matched),ignored=sum(int(x[2]) for x in matched)))
 audit=dict(at=now(),build=222,tag=tag,installed=False,parent=RECEIPT,source=v['source'],attestation=sha(path/'valid.json'),checked=lookup,markers=symbols,cpu=count,
  sha_parent_A1=digest(json.dumps(old['libs']['A1'],sort_keys=True).encode()),variants=len(old['libs']['bench219']),meter=v['meter'],results='file identity only, no device claim')
 put(asm/'local-proof.json',audit)
 print('identity, markers OK',count,v['source'],len(lookup))
if __name__=='__main__':audit(sys.argv[1])
