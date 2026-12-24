"""Independently prove that all bytes of the specialised mixed night library
come from this arm's hardware source and only the stock A1 at_night transform.
No exemptions to the source, ray or derivative checks for timed paths.
"""
from common import *
import argparse
def night(raw):
 old=b"""bool at_night(
    constant Globals& g
) {
    float _e3 = g.sun.w;
    bool _e6 = sunset(g);
    return (_e3 == 0.0) && !(_e6);
}
"""
 new=b"""bool at_night(
) {
    return true;
}
"""
 require(raw.count(old)==1 and raw.count(b'at_night(')==raw.count(b'at_night(g)')+1,'night signature or other invocation')
 return raw.replace(old,new).replace(b'at_night(g)',b'at_night()')
def prove(path):
 h,n=[(path/f'{k}.metal').read_bytes() for k in ('hardware','night')]
 require(night(h)==n,'night output mismatch '+str(path))
 require(night(h.replace(b'at_night(g)',b'at_night(g) /*drift*/',1))!=n and night(h)!=n[:-1]+bytes([n[-1]^1]),'negative control')
 return dict(hardware=digest(h),night=digest(n),bytes=len(n),calls=h.count(b'at_night(g)'),mutations_rejected=2)
def check(tag,out):
 r=D/'packages'/tag/'proof';m=load(r/'valid.json');mix=D/'work'/('mix-'+tag); opt=load(mix/'mix.json')
 require(m['source']==sha(mix/'src.sha256')==opt['manifest'],'frozen sources')
 out.mkdir()
 root=r/'src/graphics/src/apple/bench219'
 entries={'A1':prove(D/'baseline/A1')}
 for path in sorted(root.iterdir()):
  if not path.is_dir():continue
  arm=path.name
  p=mix/(arm+'.json')
  freeze=load(p)
  src=prove(path);src['freeze']=sha(p)
  require(all(sha(path/(name+'.metal'))==v for name,v in freeze['cand_sha256'].items()),'unexpected metal')
  src['diagnostic_only']=arm=='GP'
  if not src['diagnostic_only']:
   require(not any(freeze[x] for x in ('allow_missing','allow_bind','allow_ray_kernel','waive')),'exception in timing library')
   js=out/(arm+'.json')
   checker=Path(opt['patches']['M1']['path'])/'msl219.py'
   ret=subprocess.run([sys.executable,'-B',checker,'check',D/'baseline/A1',path,freeze['mode'],'--frozen',p,'--package','--json',js],capture_output=True)
   block=[f for f in load(js)['findings'] if f['level']=='FAIL']
   require((ret.returncode==1 if block else ret.returncode==0) and all(f['cat']=='进包' and f['lib']=='night' and '无法对链' in f['msg'] for f in block),'unresolved package '+arm+str(block)[:280])
   src.update(m1=sha(js),replacement_for_unproven_night=len(block),check=sha(checker))
  entries[arm]=src
 require(set(entries)==set(opt['args']['arms'].split(','))|{'A1'},'coverage')
 put(out/'index.json',dict(at=now(),tag=tag,source=m['source'],release=sha(r/'valid.json'),tool=sha(Path(__file__)),proof=entries))
 print(tag,'full byte match',list(entries))
if __name__=='__main__':check(slug(sys.argv[1]),D/'reviews'/slug(sys.argv[2]))
