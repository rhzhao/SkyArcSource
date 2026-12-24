"""Expand a small frozen CPU terrain subset, restoring lighting and canopy for byte validation."""
from replay4 import *
from terrain import src,piece,exact
def generate():
    # All code inputs read from the previous frozen CPU sample or from 230.
    source=src(T/'proof/grove_cpu.rs')
    base=B/'src/world'
    world=src(B/'src/world.rs')
    light=src(base/'lighting.rs')
    period=src(base/'lighting/period.rs')
    trees=src(base/'grove.rs')
    # Restore the exact CPU daylight and dusk masks, normals and canopy integration.
    period=piece(period,'pub(crate) const DAY_SUN:', '/// Smoothstep fade')
    body=piece(light,'use super::NODES;','// Every second 16 m post')
    body=exact(body,'pub(crate) mod period;','mod period{'+period+'}')
    body='mod lighting {use crate as sky_world;'+body+'}\n'
    actual=piece(world,'fn terrain_vertex(bake:', 'struct Dice(u32);')
    actual=exact(actual,'bake: lighting::Bake','_:()')
    actual=exact(actual,'paint: bake.mask','paint: lighting::Bake::Survey.mask')
    source=exact(source,piece(source,'fn terrain_vertex(bake:()', 'fn detailed(id:'),body+actual)
    canopy=piece(trees,'fn canopy(atlas:', 'fn fan_height(').replace('super::lighting::','lighting::')
    source=exact(source,'fn fan_height(',canopy+'fn fan_height(')
    source=exact(source,'let stems = &mut self.vertices[first_stem..];',
                 'canopy(Some(127),lighting::Bake::Survey,&mut self.vertices,first_stem,x,z);let stems = &mut self.vertices[first_stem..];')
    source=source[:source.index('fn plan(wanted:')]
    source+='include!("'+str(Q/'attest.rs')+'");}\nfn main(){cpu::run()}\n'
    return source
def captures():
    bank={};selected=defaultdict(set);counts={}; catalogs=[]
    for i in ('i01','i02','i03','i04'):
        catalog=M/i/'fixed.txt'
        digest(catalog)
        catalogs.append(catalog.read_bytes())
        for line in catalog.read_text().splitlines():
            if line.startswith(('page','land=')):
                k,v=line.split('=',1)
                assert bank.setdefault(k,v)==v
        for s in LOCK:
            for n in range(4 if i in ('i01','i02')else 1):
                path=M/i/'data'/f'{s}-{n:04d}'
                t=path.with_name(path.name+'-tiles.bin');f=path.with_name(path.name+'-fine.bin')
                digest(t);digest(f)
                ids=json.loads(f.read_text())
                tiles=dict(line.split('=',1)for line in t.read_text().splitlines())
                for uid in ids:
                    key=str(uid)
                    assert bank.setdefault(key,tiles[key])==tiles[key]
                selected[s].add(tuple(ids))
                counts[(i,s,n)]=(len(tiles),len(ids))
    assert len(set(catalogs))==1
    assert len(selected)==12 and all(len(v)==1 for v in selected.values())
    return bank,selected
def attest(label):
    guard()
    bank,selected=captures()
    ids=sorted({q for groups in selected.values()for seq in groups for q in seq})
    table('tile_ids.csv','tile',[(i,)for i in ids])
    chosen=Q/'tmp'/('survey_'+label+'.rs');code=generate()
    with chosen.open('x')as f:f.write(code)
    digest(Q/'attest.rs')
    cpu('attest',chosen,label)
    rows=[];checks=[]
    for r in read('byte_check.csv'):
        k=r['label'];row=bank[k].split(':')
        a=list(r.values())[1:]
        assert len(row)==10
        status=[int(v==w)for v,w in zip(a,row[:8])]
        rows.append((k,*status,row[8],row[9]))
        if not all(status):checks.append((k,status))
    table('attested.csv','label vbytes vsha ibytes isha indices cut glass vertices facade index_kind',rows)
    print('geometry bytes',len(rows),'entries, disagreements',len(checks),checks[:4],flush=True)
    assert len(rows)==len(ids)+23
    store('attest.sha256')
    assert not checks
if __name__=='__main__':attest(sys.argv[1])
