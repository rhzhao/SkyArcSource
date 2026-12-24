"""Run only in-memory geometry callbacks, never authoring CLI/build/file outputs.
Paired registration records form a conservative source map for unclustered faces.
"""
import sys, os, csv, ast, hashlib, json, zlib, struct, inspect, functools, gc
from pathlib import Path
from collections import Counter
from policy import ROOT, K, PACK, classify, EAST
HERE=Path(__file__).resolve().parent
if not (Path.cwd()==HERE and sys.dont_write_bytecode and os.environ.get('TMPDIR')==str(HERE/'tmp')):
    raise RuntimeError('Run locally with TMPDIR=$PWD/tmp and -B')
sys.path.insert(0,str(K))

# Imports of atlas145/revision147/148 attempt mkdir(exist_ok=True) on existing
# asset directories. Suppress those calls. Block file mutation outside the job.
_oldmkdir=Path.mkdir
def readonly_mkdir(p,*a,**kw):
    if not p.resolve().is_relative_to(HERE):
        if p.is_dir() and kw.get('exist_ok'): return
        raise RuntimeError(f'forbidden mkdir {p}')
    return _oldmkdir(p,*a,**kw)
Path.mkdir=readonly_mkdir
import atexit
read_inputs=set()
def log_reads():
    fn=HERE/(Path(sys.argv[0]).stem+'.reads.sha256')
    inputs=sorted(read_inputs)
    with fn.open('w') as handle:
        for p in inputs:
            if p.is_file(): handle.write(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n')
atexit.register(log_reads)
def guard(event,args):
    if event=='open' and isinstance(args[0],str) and args[0].startswith(str(ROOT)+'/'):
        src=Path(args[0])
        if src.relative_to(ROOT).parts[0] in ('graphics','reports','fixtures','maps') and '__pycache__' not in src.parts:
            read_inputs.add(src)
    if event=='subprocess.Popen' and args[0]=='lscpu': raise FileNotFoundError('lscpu unavailable')
    if event in ('os.remove','os.rename','os.rmdir','os.link','os.symlink','os.chmod','os.system','subprocess.Popen','socket.connect'):
        raise RuntimeError(event)
    if event=='os.mkdir' or (event=='open' and args[2] & (os.O_RDWR|os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_APPEND)):
        if not isinstance(args[0],int) and not Path(args[0]).resolve().is_relative_to(HERE):
            raise RuntimeError((event,args[0]))
sys.addaudithook(guard)
import shapely as sh
import scipy
import numpy as np
assert (sh.__version__,scipy.__version__,np.__version__)==('2.0.7','1.13.1','2.0.2')
import register150 as reg
_choose,_record=reg.choose,reg.record
# Each choice must belong to the SAME polygon and caller as the final record.
openings={}
saved={}
logged={}
def callsite(fr):
    return (fr.f_globals['__name__'],fr.f_code.co_name)
def mark(m,g,*args,**kw):
    fr=sys._getframe(1)
    openings[id(m),id(fr),reg.center(g)]=(m.faces,m.indices//3,fr.f_lineno)
    return _choose(m,g,*args,**kw)
def seal(m,g,*args,**kw):
    fr=sys._getframe(1)
    key=id(m),id(fr),reg.center(g)
    first= openings.pop(key,None)
    uid=_record(m,g,*args,**kw)
    row=reg.registry(m).rows[-1]
    assert uid==row['id'] and uid not in logged
    label,why=classify(row['family'],row['use'],row['materials'],row['bays'],row['roof'])
    mod,fn=callsite(fr)
    rowinfo=dict(id=uid,layer=m.component,x=row['x'],z=row['z'],use=row['use'],family=row['family'],
                 finish=row['materials'],bays=row['bays'],roof=row['roof'],style=label,reason=why,
                 open_fraction=round(1-EAST[row['family']][1],3) if row['family'] in EAST else '',
                 caller=mod+'.'+fn,record_line=fr.f_lineno,begin_line='',face0='',face1='',
                 tri0='',tri1='',provenance='no_unique_begin',geometry_hash='')
    marker=saved.pop((id(m),reg.center(g)),None)
    if marker is not None:
        assert first is None or first[0]==m.faces
        f0,t0,begin,f1,t1,end=marker
        rowinfo.update(begin_line=begin,face0=f0,face1=f1,tri0=t0,tri1=t1,provenance='named_generator_subrange')
    elif first and first[0]<m.faces:
        rowinfo.update(begin_line=first[2],face0=first[0],face1=m.faces,tri0=first[1],tri1=m.indices//3,provenance='same_caller_choose_record')
    logged[uid]=rowinfo
    return uid
reg.choose,reg.record=mark,seal
import revision150 as q
import revision152 as v
# sports150 binds road at import time, so mirror revision152.bind() first.
q.bind()
import civic150,industrial150,waterfront150,sports150,port150,landmarks150
assert str(q.ROOT)==str(ROOT)
import spans
spans.inject(reg,saved,port150,civic150,landmarks150)
# For single-address generator callbacks that choose() after issuing faces,
# the entry and the return delineate the authored group. Do not split
# multi-address groups (town wall, castle...) by nearest centroid.
def single(mod,name):
    orig=getattr(mod,name)
    @functools.wraps(orig)
    def call(m,*a,**kw):
        f0,t0=m.faces,m.indices//3
        catalog=reg.registry(m)
        start=len(catalog.rows)
        result=orig(m,*a,**kw)
        regs=catalog.rows[start:]
        if len(regs)==1 and m.faces>f0:
            info=logged[regs[0]['id']]
            if info['face0']=='':
                info.update(face0=f0,face1=m.faces,tri0=t0,tri1=m.indices//3,
                            begin_line=orig.__code__.co_firstlineno,provenance='single_address_callback')
        return result
    setattr(mod,name,call)
for mod,functions in [(v,['watch','exhibition']),(civic150,['temple','lookout']),
                      (industrial150,['_stack']),(waterfront150,['hotel']),
                      (sports150,['arena','stadium']),(port150,['_signal_box','_gate']),
                      (landmarks150,['_frame','theatre'])]:
    for func in functions: single(mod,func)
# Stop the revision152 routine before the registry/asset-writing section.
src=inspect.getsource(v.build)
assert src.count('    reg=m.catalogue\n')==1
exec(src[:src.index('    reg=m.catalogue\n')].replace('def build(i):','def trace_layer(i):')+'    return m\n',vars(v))
paths=[ROOT/'reports/world150/inventory.csv']+[ROOT/f'reports/world152/{i:02d}.csv' for i in (3,4,6)]
def readrows(f):
    with f.open(encoding='utf-8-sig') as h: return list(csv.DictReader(h))
old=readrows(paths[0])
lots=json.loads((ROOT/'reports/world150/lots.json').read_text())['features']
assert [f['id'] for f in lots]==[row['id'] for row in old]

def original_registry(zone):
    # Recover all previous old-atlas components in their authoring order.
    registry=reg.Registry()
    for row,feat in zip(old,lots):
        if int(row['id'][:2])>=zone: break
        r=dict(row)
        for k in ('x','z','height'): r[k]=float(r[k]) if r[k] else None
        for k in ('door','curb'): r[k]=ast.literal_eval(r[k]) if r[k] else None
        registry.ids.add(r['id'])
        registry.rows.append(r)
        registry.cells[reg.index(r['x'],r['z'])].append(r)
        registry.footprints.append(sh.geometry.shape(feat['geometry']))
    return registry

def csvout(path,rows):
    with open(path,'w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def digest(data): return hashlib.sha256(data).hexdigest()
def replay(i):
    print('replay',i,flush=True)
    logged.clear()
    openings.clear()
    newer=i in (3,4,6)
    sheet=ROOT/f'reports/world152/{i:02}.csv' if newer else paths[0]
    expected=[r for r in readrows(sheet) if int(r['id'][:2])==i]
    if newer: m=v.trace_layer(i)
    else:
        q.bind()
        m=reg.mesh_for_test()
        m.component=i
        m.catalogue=original_registry(i)
        q.build(m,i)
    body=zlib.decompress(PACK[i].read_bytes())
    header=struct.unpack_from('<8sIII',body)
    assert header[0]==b'KOVIK005'
    exact=(m.faces,m.vertices,m.indices)==header[1:] and memoryview(body)[20:20+len(m.records)]==m.records
    identity=[r['id'] for r in expected]==list(logged.keys())
    meta=all(all(str(logged[r['id']][k])==r['materials' if k=='finish' else k] for k in ('x','z','use','family','finish','bays','roof')) for r in expected) if identity else False
    print('layer',i,'submitted header',header,'generator',m.faces,m.vertices,m.indices,'bytes',exact,'identity',identity,'attributes',meta,flush=True)
    if not exact:
        for j,(aa,bb) in enumerate(zip(m.records,memoryview(body)[20:])):
            if aa!=bb: print('first_mismatch_byte',j,aa,bb); break
    last=0
    token=digest(m.records)
    assert not saved, saved
    for r in sorted(logged.values(),key=lambda x:int(x["face0"]) if x["face0"]!="" else 10**9):
        if r['face0']!='':
            assert r['face0']>=last and r['face1']<=m.faces and r['tri0']<r['tri1']
            last=r['face1']
            r['geometry_hash']=token
        if not exact or not meta:
            r.update(face0='',face1='',tri0='',tri1='',begin_line='',geometry_hash='',provenance='unmatched_packet_or_registry')
    counts=Counter((r['style'],r['provenance']) for r in logged.values())
    print('counts',counts,flush=True)
    csvout(f'objects{i:02d}.csv',list(logged.values()))
    return dict(layer=i,archive=str(sheet),packet=str(PACK[i]),packet_hash=digest(PACK[i].read_bytes()),
                face_hash=digest(m.records),face_bytes=len(m.records),n_records=len(logged),registered=len(expected),
                faces=m.faces,triangles=m.indices//3,face_stream_exact=int(exact),registration_exact=int(identity),metadata_exact=int(meta))
if __name__=='__main__':
    layers=list(map(int,sys.argv[1:])) or [6,4,1,2,3,5,7]
    for i in layers:
        assert 1<=i<=7
        csvout(f'proof{i:02d}.csv',[replay(i)])
        gc.collect()
