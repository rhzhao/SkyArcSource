"""Stream the two completed exports, materialize only rows of the single named target PID."""
import array,csv,hashlib,json,os,resource,sys,xml.etree.ElementTree as ET,zlib
from pathlib import Path
from collections import Counter,defaultdict
ROOT=Path(__file__).resolve().parent
D=ROOT.parents[2]
R=D/'runs/10-trace'
M=D/'analysis/metal'
PID=47470
NAME='SkyArcApple'
SCHEMA={
 'intervals': 'start duration name label pso-label event-name shader-type percent-of-kick total-kick-percent color event-priority process gpu channel-name event-depth connection-UUID'.split(),
 'shader-list': 'timestamp name label pso-name id pc-start pc-end shader-type process gpu'.split()}
PINS={}
def need(v,why):
    if not v:raise ValueError(why)
def digest(path,expected=None):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    if expected is not None:need(expected==h.hexdigest(),'digest mismatch')
    PINS[str(path)]=h.hexdigest()
    return h.hexdigest()
def js(p):
    digest(p)
    return json.loads(p.read_text())
def rows(p):
    digest(p)
    with p.open(newline='') as f:return list(csv.DictReader(f))
def write(p,data):
    with p.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(data)
def identity():
    meta=js(R/'target.json')
    need(meta['pid']==PID and meta['bundle']=='org.skyarc.flightlab' and meta['executable_sha']=='3f29e0f55ea0b5f0c5744ee9587ceee21ab0aca4083f751182e0874fccdb3709','target mismatch')
    x=js(R/'spec.json')
    t=js(R/'trace-only.json')
    f=js(R/'data/nora219.json')
    need(x['build']==231 and x['arm']=='F' and x['purpose']=='trace-only' and x['ablate']=='f' and
         x['args']==['--quality','1','--duo','nora','--run',f['run'],'--only-period','0','--experiment219','F','--ablate','f'],'diagnostic request')
    need(not t['scored'] and t['returncode']==0 and f['rows']==962 and f['build']=='231' and f['period']==0 and f['quality']==1 and f['mode']=='nora' and not f['interrupted'],'run mismatch')
    lab=f['lab']
    need(lab['actual']==lab['requested']=='F' and not lab['partial'] and lab['libs']['daylight']['loaded'] and lab['libs']['daylight']['origin']=='F' and 'rt=true rt_render=true requested=true active=true' in lab['rt'],'actual route')
    sha=lab['libs']['daylight']['sha256']
    digest(D/'work/f231/graphics/src/apple/bench219/F/daylight.metal',sha)
    flights=[R/'data'/(name+'.csv') for name in ('flight','nora','route218')]
    for p in flights:need(f'{zlib.crc32(p.read_bytes()):08x}'==f['files_crc32'][p.name],'flight CRC')
    tables=[rows(p) for p in flights]
    need(all(len(table)==962 for table in tables),'row count')
    for i,(a,b,c) in enumerate(zip(*tables),1):
        need(b['serial']==c['serial']==str(i) and a['t']==b['t'] and a['id']==b['id'] and b['aircraft']=='Arc07' and b['shot']=='0','position')
        need(a['quality']==a['rt']==a['fx']=='1' and a['period']==a['weather']==a['interrupted']=='0' and a['status']=='4' and
             tuple(a[k] for k in ('w','h','out_w','out_h'))==('1536','1081','2853','2007'),'settings')
        need(c['arm']==c['requested']==c['actual']==c['library_origin']=='F' and c['library']=='2' and c['used231']=='1' and c['library_sha256']==sha and c['skipped231']=='0','route')
    return dict(pid=PID,name=NAME,bundle=meta['bundle'],exe=meta['executable_sha'],build=231,arm='F',run=f['run'],msl=sha,rows=962,scored=False)
def stats(p):
    before=p.stat()
    with p.open('rb') as f:
        f.seek(max(0,before.st_size-128))
        need(f.read().rstrip().endswith(b'</trace-query-result>'),'incomplete export')
    return (before.st_ino,before.st_size,before.st_mtime_ns)
class Refs:
    """Compact byte-buffer table for XML's document-global scalar references."""
    def __init__(self):
        self.offsets=array.array('I',[0])
        self.types=bytearray([0])
        self.blob=bytearray(b'\x00')
        self.kinds={}
        self.targets=set()
        self.pids=set()
    def bind(self,e):
        if e.tag=='sentinel':return
        if 'ref' in e.attrib:return
        idx=int(e.attrib['id'])
        if e.tag=='process':
            p=e.find('pid')
            if p is not None and p.text==str(PID) and 'id' in p.attrib:self.pids.add(int(p.attrib['id']))
            if e.attrib.get('fmt')==f'{NAME} ({PID})':
                need(p is not None and (p.text==str(PID) or int(p.attrib.get('ref',-1)) in self.pids),'target fmt PID mismatch')
                self.targets.add(idx)
            return
        kind=self.kinds.setdefault(e.tag,len(self.kinds)+1)
        need(kind<255 and idx<8_000_000 and len(self.blob)<256*1024**2,'unexpected input size')
        if idx>=len(self.offsets):
            extra=max(4096,idx+1-len(self.offsets))
            self.offsets.extend(array.array('I',[0])*extra)
            self.types.extend(b'\x00'*extra)
        need(not self.types[idx],'duplicate reference')
        self.offsets[idx]=len(self.blob)
        self.types[idx]=kind
        val=e.text or ''
        fmt=e.attrib.get('fmt','') if e.tag not in ('start-time','duration','percent','uint64') else ''
        self.blob.extend(val.encode()+b'\x00'+(fmt.encode() if fmt!=val else b'')+b'\x00')
    def get(self,e):
        if e.tag=='sentinel':return '',''
        idx=int(e.attrib.get('ref') or e.attrib['id'])
        need(0<idx<len(self.offsets) and self.kinds.get(e.tag)==self.types[idx],'unresolved target reference')
        offset=self.offsets[idx]
        mid=self.blob.index(0,offset)
        end=self.blob.index(0,mid+1)
        return self.blob[offset:mid].decode(),self.blob[mid+1:end].decode()
def parse(suffix,p,out):
    initial=stats(p)
    sig=digest(p)
    refs=Refs()
    cols=SCHEMA[suffix]
    proc_at=cols.index('process')
    raw=[k for k in cols if k not in ('process','connection-UUID')]
    fmt=[k for k in raw if k in ('event-name','channel-name','shader-type','event-priority','gpu','color','event-depth','name','label','pso-label','pso-name')]
    path=out/(suffix+'.csv')
    stack=[]
    seen=None
    n=0
    with path.open('x',newline='') as dest:
        target=csv.writer(dest,lineterminator='\n')
        target.writerow(raw+[k+'_fmt' for k in fmt])
        for event,e in ET.iterparse(p,events=('start','end')):
            if event=='start':
                stack.append(e);continue
            if e.tag=='schema':
                need(seen is None and e.attrib.get('name')=='metal-shader-profiler-'+suffix,'unexpected schema')
                seen=[{s:x.findtext(s) for s in ('mnemonic','name','engineering-type')} for x in e.findall('col')]
                need([x['mnemonic'] for x in seen]==cols,'columns')
            if e.tag=='row':
                need(seen is not None and len(e)==len(cols),'shape')
                for v in e:refs.bind(v)
                proc=e[proc_at]
                if proc.tag=='process' and int(proc.attrib.get('ref') or proc.attrib['id']) in refs.targets:
                    n+=1
                    cell={}
                    for idx,k in enumerate(cols):
                        if k not in raw:continue
                        need(e[idx].tag in ('sentinel',seen[idx]['engineering-type']),'target column')
                        cell[k]=refs.get(e[idx])
                    target.writerow([cell[k][0] for k in raw]+[cell[k][1] for k in fmt])
                stack[-2].remove(e)
                e.clear()
            stack.pop()
        need(e.tag=='trace-query-result' and n>0 and len(refs.targets)==1,'target root/identity missing')
    need(stats(p)==initial,'XML changed during scan')
    digest(p,sig)
    return dict(path=str(p),sha256=sig,columns=seen,target_rows=n,target_refs=len(refs.targets),output=digest(path))
def main():
    out=(ROOT/(sys.argv[1] if len(sys.argv)>1 else 'rows')).resolve()
    need(out.parent==ROOT and not out.exists(),'fresh local output')
    auth=identity()
    files={s:M/('metal-shader-profiler-'+s+'.xml') for s in ('shader-list','intervals')}
    for p in files.values():stats(p)
    out.mkdir()
    info={}
    for s,p in files.items():
        info[s]=parse(s,p,out)
        print(s,info[s]['target_rows'],flush=True)
    (out/'checks.json').write_text(json.dumps(dict(target=auth,tables=info,peak_rss_raw=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,pins=PINS),indent=2)+'\n')
if __name__=='__main__':main()
