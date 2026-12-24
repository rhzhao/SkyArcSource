"""Procedural bodies on atlas154 have no registered IDs. List their separate
source keys only. Keep all 08 unregistered in the main comparison."""
import inspect,struct,zlib
from collections import Counter
from replay import csvout,digest,PACK
import revision154 as g
m=g.m
spans=[]
def note(start,f,kind,line,design):
    f0,t0=start
    assert f0<m.faces and t0<m.indices//3
    spans.append(dict(source_key=f'08-{kind}-{f.x:.4f}-{f.z:.4f}',family=kind,
              start_line=line,design=design,x=f.x,z=f.z,face0=f0,face1=m.faces,
              tri0=t0,tri1=m.indices//3,registered=0,style='U',route='F'))
g.note=note
def inject(name,markers):
    body,first=inspect.getsourcelines(getattr(g,name))
    for i,txt in markers.items():
        s=body[i-first]
        assert s.strip()
        body[i-first]=s[:len(s)-len(s.lstrip())]+txt+'\n'
    exec(''.join(body),vars(g))
orig=g.lodge
def lodge(f,bays,levels,style,hotel=False):
    start=m.faces,m.indices//3
    orig(f,bays,levels,style,hotel)
    note(start,f,'hotel' if hotel else 'lodge',42,f'bays={bays},levels={levels},variant={style}')
g.lodge=lodge
inject('port',{125:'start=m.faces,m.indices//3; f.box(0,0,5.4,42,42,1.15,stone)',
               137:"note(start,f,'pyramid',125,'apex25'); berth=P['berths'][2]",
               144:'start=m.faces,m.indices//3; f.box(0,0,4,36,101,2.33,stone)',
               162:"note(start,f,'berth_hall',144,'36x101'); exclude=Polygon(rect(f.x,f.z,40,105,f.a))"})
inject('resort',{230:'start=m.faces,m.indices//3; y=plinth(f,30,32)',
                 250:"m.beam(f.p(-3,-16,y+.08),f.p(-3,-22,m.ground(*f.xy(-3,-22))+.3),3,.22,stone,48,0); note(start,f,'villa',230,f'w={w},wall={wall}')"})
inject('cape',{314:"pass  # skip external write",
               321:"start=m.faces,m.indices//3; base=plinth(unit,w+7,d+6)",
               326:"unit.box(u,0,base+6.65,2.7,d-2,.32,steel)\n        note(start,unit,'maintenance',321,f'w={w},d={d}')",
               331:"start=m.faces,m.indices//3; y=plinth(f,121,111,'aaa8a0')",
               353:"note(start,f,'cape_facility',331,'121x111'); rng=random.Random(60)"})
g.port()
g.resort()
g.cape()
g.network150.finish(m)
raw=zlib.decompress(PACK[8].read_bytes())
assert struct.unpack_from('<8sIII',raw)==(b'KOVIK005',m.faces,m.vertices,m.indices)
assert memoryview(raw)[20:20+len(m.records)]==m.records
assert all(a['face1']<=b['face0'] for a,b in zip(spans,spans[1:]))
assert len(spans)==len({p['source_key'] for p in spans})
csvout('procedural08.csv',spans)
csvout('proof08.csv',[dict(layer=8,archive='no_register',packet=str(PACK[8]),packet_hash=digest(PACK[8].read_bytes()),
    face_hash=digest(m.records),face_bytes=len(m.records),n_records=len(spans),registered=0,faces=m.faces,triangles=m.indices//3,
    face_stream_exact=1,registration_exact='',metadata_exact='')])
print('layer 08 exact', len(spans),Counter(p['family'] for p in spans))
