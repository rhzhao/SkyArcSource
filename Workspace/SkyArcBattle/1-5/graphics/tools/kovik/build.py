"""Compile the two-scale Kovik plan into one deterministic city pack."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import importlib, json
from mesh import *
from terrain import P,build as grade
import architecture,transport
from scipy.ndimage import binary_dilation

def streetscape(m,p):
    buildings=[G(a)for a in p['ordinaryBuildings']+p['hillside']['homes']+p['industrialQuarter']['buildings']+p['lots']]
    town=sh.union_all([g.buffer(3.6,quad_segs=2) for g in buildings])
    roads=sh.union_all([G(a).buffer([4.3,7.3,10.7][a['roadClass']],quad_segs=2)for a in p['roads']])
    areas=[transport.west_alignment().buffer(12),town,roads,G(p['railway']['reserve']),G(p['river']).buffer(8),G(p['lake']),G(p['southPark']),
           G(p['amusement']),G(p['historic']['wall']['reserve']),G(p['port']),G(p['port']['cruise']),G(p['port']['railYard']),G(p['sports']),
           G(p['cbd']['landmarkReserve']),*[G(a)for a in p['parks']]]
    z,x=np.mgrid[0:768,0:768]
    # 36 ten-metre samples per 64 m culling cell. Bit order matches city_floor.
    pavement=sh.union_all([town,roads]);sh.prepare(pavement)
    ground=sh.contains_xy(pavement,(x+.5)*64/6-2048,(z+.5)*64/6-7168)
    vec=ground.reshape(128,6,128,6).transpose(0,2,1,3).reshape(16384,2,18)
    bits=np.sum(vec*(1<<np.arange(18)),axis=2)
    rows=np.flatnonzero(np.any(bits,axis=1))
    np.c_[rows,bits[rows]].astype('<u4').tofile(OUT/'paving.bin')
    z,x=np.mgrid[-5632:-512:8,512:4608:8]
    mask=sh.union_all(areas)
    sh.prepare(mask)
    cleared=binary_dilation(sh.contains_xy(mask,x+4,z+4),iterations=2)
    np.packbits(cleared,bitorder='little').tofile(OUT/'canopy.bin')
    # Avenues that have real space, no planting at intersections or on tracks.
    rng=random.Random(84)
    occupied=sh.union_all([mask.buffer(1.6),G(p['industrialQuarter'])])
    sh.prepare(occupied)
    spaces=set()
    for obj in p['roads']:
        k=obj['roadClass']
        if obj['name']=='西渡大桥' or k==0:continue
        for line in parts(G(obj)):
            if line.length<20: continue
            for r in transport.frame(m,line,9)[1:-1:2]:
                for side in [-1,1]:
                    u,y,v=transport.pt(r,side*(9.7 if k==1 else 13.1))
                    cell=(int(u//8),int(v//8))
                    if cell in spaces or sh.contains_xy(occupied,u,v) or m.ground(u,v)<4:continue
                    m.tree(u,v,rng.uniform(6,10.4))
                    spaces.add(cell)
def assemble():
    m=Mesh(grade())
    architecture.build(m,P)
    transport.streets(m,P);transport.rail(m,P)
    streetscape(m,P)
    return m
if __name__=='__main__':
    m=assemble()
    for name in ['nora','sora','hillside','nordic','cbd','west','docks','parks','leisure']:
        v=m.vertices
        importlib.import_module(name).build(m,P)
        print(name,m.vertices-v,flush=True)
    m.save()
    files={f.name:dict(bytes=f.stat().st_size,sha256=sha256(f.read_bytes()).hexdigest())for f in sorted(OUT.iterdir())
           if f.suffix in ['.json','.bin','.z','.f32'] and f.name!='manifest.json'}
    stats=dict(city='Kovik',version=5,units='m',parcels=Counter(b['zone'] for b in P['ordinaryBuildings']),
               canal_houses=len(m.nora_roofs),hillside=len(P['hillside']['homes']),cbd={f['id']:f['storeys'] for f in P['lots']},
               reserve='S4',roads=len(P['roads']),bridges=len(P['bridges']),rail='Nora freight to Sora',
               lighting='real-time',vertices=m.vertices,triangles=m.indices//3,trees=len(m.trees),
               routes=len(m.roads),lamp_posts=len(m.lamps),files=files)
    (OUT/'manifest.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2)+'\n')
