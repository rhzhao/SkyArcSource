"""Reconstruct 230 survey detail costs and stem positions from geometry-only slices."""
from terrain import *
WLD=B/'src/world'
def fixture(body):
    def substitute(m):
        path=(WLD/m.group(1)).resolve()
        digest(path)
        return 'include_bytes!("'+str(path)+'")'
    return re.sub(r'include_bytes!\("([^"]+)"\)',substitute,body)
def district():
    # Only filters which affect placement. No renderer or live simulation.
    d=src(WLD/'district.rs')
    commons=src(WLD/'district/commons.rs')
    s=src(WLD/'district/studio06.rs')
    bounds=''
    for name in ['DOWNTOWN','ISLAND']:
        bounds+=piece(s,'pub(in crate::world) const '+name,'];')+'];\n'
    bounds=bounds.replace('pub(in crate::world)','pub(super)')
    return 'mod district{use crate as sky_world;mod studio06{'+bounds+'}mod commons{'+piece(commons,'fn north(','fn ring(')+'}\n'+piece(d,'fn inside(poly:', '#[test]')+piece(d,'pub(super) fn reserve(x:','// Read incrementally')+'}\n'
def exclusions():
    k=src(WLD/'kovik.rs')
    cov=piece(k,'pub(super) fn port_clear','fn tree(')+piece(k,'fn atlas_cell(','#[test]')
    l=src(WLD/'lodge.rs');c=src(WLD/'lodge/cable.rs')
    cable=piece(c,'const START:','const UP:')+piece(c,'pub(super) fn reserve(','fn ground(')
    lodge=piece(l,'const X:','const Z:')+l[l.index('const Z:'):].splitlines()[0]+'\n'+piece(l,'pub(super) fn reserve(','fn at(')
    return district()+'mod cov{'+fixture(cov)+'}\nmod lodge{mod cable{use glam::Vec3;'+cable+'}'+lodge+'}\n'
def grove():
    w=src(B/'src/world.rs')
    g=src(WLD/'grove.rs')
    loc=piece(g,'pub(crate) fn ranges(','// Integrate projected')
    loc=exact(loc,'atlas.map_or_else(||super::kovik::cleared(x,z),|mask|super::kovik::zone(x,z)&mask!=0)','cov::zone(x,z)&atlas.unwrap()!=0')
    loc=exact(loc,'super::kovik::port_clear','cov::port_clear')
    loc=exact(loc,'super::lodge::reserve','lodge::reserve')
    # Both driveway OnceLocks are unset in the non-survey143 branch with the fused packet.
    loc=exact(loc,'|| super::streets::on_drive(x, z)','')
    for name in ['streets.rs','streets/parcels.rs','streets/parking.rs']:digest(WLD/name)
    rng=piece(w,'struct Dice(u32);','impl Mesh {\n    pub(crate) fn face')
    loc+=piece(g,'fn fan_height(','        canopy(self.atlas,')+piece(g,'        let stems = &mut self.vertices[self.glass_start','#[cfg(test)]')
    loc=exact(loc,'self.glass_start = self.vertices.len() as u32;','let first_stem=self.vertices.len();')
    loc=exact(loc,'self.glass_start as usize','first_stem')
    loc=exact(loc,'protected(px,pz,self.atlas)','protected(px,pz,Some(127u8))')
    loc=exact(loc,'super::bed(px, pz)','crate::relief::surface(px as f64,pz as f64)as f32')
    return rng+fixture(loc)
def stream():
    g=src(S/'geometry.rs')
    a=piece(g,'fn plan(wanted:', 'pub(super) struct Stream')
    b=piece(g,'        let future = p + v.clamp_length_max','        let mut keep =')
    b=exact(b,'let mut wanted = std::mem::take(&mut self.candidates);','let mut wanted=vec![];')
    b=exact(b,'&self.costs, self.limit','known,LIMIT')
    return a+'fn want(p:Vec3,v:Vec3,tiles:&[Tile],active:&BTreeMap<usize,u64>,known:&[Option<u64>;TILE_COUNT])->Vec<(usize,f32)>{\n'+b.replace('self.active','active')+'wanted\n}\n'
def foliage():
    guard()
    seq=defaultdict(list)
    for name in sorted({r['run']for r in read('reads.csv')}):
        q=tuple(nums(t,'serial rep uploads charged')for t in read(M/name/'observed.csv'))
        seq[q].append(name)
    assert sorted(map(len,seq))==[10,88,123]
    table('sequences.csv','series serial rep uploaded charged',[(len(q),*r)for q in seq for r in q])
    table('series.csv','series run',[(len(q),a)for q,n in seq.items()for a in n])
    for p in [D/'tools/metalhost/test.rs',S/'route/nora.rs']:digest(p)
    rootfn=root()+piece(src(WROOT/'lib.rs'),'pub fn airfield_reserve','// Shared by ground')
    fn=functions()
    fn=exact(fn,'m\n}\nfn coarse()', 'let start=m.vertices.len(); m.decorate(x,z,&fans); let _=start;m\n}\nfn coarse()')
    source=rootfn+'\n#[allow(private_interfaces)]mod cpu{\ninclude!("'+str(T/'scan.rs')+'");\n'+fn+exclusions()+grove()+stream()+'\ninclude!("'+str(T/'stems.rs')+'");\n}\nfn main(){cpu::run()}\n'
    with open('grove_cpu.rs','x')as f:f.write(source)
    compile_tool(Path('grove_cpu.rs'),'grove_cpu')
    store('grove.sha256')
    results=read('stream.csv')
    bad=[r for r in results if r['uploads']!=r['prior_n']or r['charged']!=r['prior_bytes']]
    print('stream groups',len(seq),'runs',sum(map(len,seq.values())),'rows',len(results),'disagree',len(bad),bad[:2])
if __name__=='__main__':foliage()
