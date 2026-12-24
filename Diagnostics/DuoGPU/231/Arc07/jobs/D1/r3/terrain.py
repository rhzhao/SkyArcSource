"""Extract only height/position/index functions from pinned 230; build a standalone CPU check."""
from build import *
WROOT=(B.parent/'crates/sky-world/src').resolve()
def src(p):
    digest(p);return p.read_text()
def piece(text,start,end):
    a=text.index(start);return text[a:text.index(end,a)]
def exact(text,a,b):
    assert text.count(a)==1,a
    return text.replace(a,b)
def adjusted(text):
    def abs_fixture(match):
        p=(WROOT/match.group(1)).resolve()
        digest(p)
        return 'include_bytes!("'+str(p)+'")'
    return re.sub(r'include_bytes!\("([^"]+)"\)',abs_fixture,text)
def root():
    h=piece(src(WROOT/'lib.rs'),'pub const HALF_EXTENT','pub fn floor(')
    for name in ['archipelago','eastern','kovik','regions','plan']:
        p=WROOT/(name+'.rs')
        body=src(p)
        for path in re.findall(r'include_bytes!\("([^"]+)"\)',body):
            digest(WROOT/path)
        h+='\n#[path="'+str(p)+'"] mod '+name+';'
    relief=exact(src(WROOT/'relief.rs'),'.min(6),','.min(1),')
    h+='\nmod relief {\n'+relief+'\n}\n'
    return adjusted(h)
def functions():
    w=src(B/'src/world.rs')
    for p in [B/'src/session.rs',B/'src/world/lighting.rs',B/'src/world/water.rs',S/'scene.rs',S/'geometry.rs',S/'frame.rs',G]:digest(p)
    out='use crate as sky_world;\n'+piece(w,'pub const SPAN:','pub const TILE_COUNT:')
    # same height selection, omit normals, lighting, packing and decorations.
    out+='fn terrain_vertex(bake:(),x:f32,z:f32)->Vertex {\n'+piece(w,'    let coast = x as i32','    let r = if (y - sky_world')+'Vertex{p:[x,y,z],..Vertex::zeroed()}\n}\n'
    start=w.index('pub(crate) fn detailed_map(')
    hi=piece(w[start:],'    let (i, j) = (id % SIDE','    m.cut = m.indices.len()')
    hi=exact(hi,'let mut m = Mesh { bake,atlas, ..Default::default() };','let mut m = Mesh::default();')
    out+='fn detailed(id:usize)->Mesh { let bake=();\n'+hi+'m\n}\n'
    base=piece(w[w.index('pub(crate) fn terrain_for('):],'    let mut m = Mesh::default();','    m.cut = m.indices.len()')
    base=exact(base,'let height = lighting::heights();','let height = crate::relief::grid();')
    out+='fn coarse()->Mesh{\n'+base+'''
    for i in nodes {
        let q=i as usize;
        m.vertices.push(terrain_vertex((),(q % NODES) as f32 * 16. - SPAN,(q / NODES) as f32 * 16. - SPAN));
    }
    assert!(m.vertices.iter().all(|v|SurveyVertex::quantize(v).xyz==v.p));
    m
}
'''
    out+=piece(w,'fn eastern_water(','// The editor exports')
    kr=piece(src(B/'src/world/kovik.rs'),'pub(super) fn water(m:','#[cfg(test)]')
    kr=exact(kr,'pub(super) fn water(m:','fn kovik_water(m:')
    out+=exact(kr,'m.atlas.is_none_or','Some(127u8).is_none_or')
    ml=piece(src(B/'src/world/mainland.rs'),'const DISTANCES:','#[test]')
    ml=exact(ml,'pub(super) fn backdrop(m: &mut Mesh, bake: lighting::Bake) {','fn backdrop(m:&mut Mesh){let bake=();')
    out+=exact(ml,'lighting::heights()','crate::relief::grid()')
    lake=piece(w,'        let (cx, cz, y, rx, rz, angle) =','        if bake == lighting::Bake::Sunset')
    ring=piece(w,'            const RINGS: u32 = 80;','        } else {\n            for k in 0..128')
    ring=exact(ring,'let legacy_shadow = bake == lighting::Bake::Sunset;','')
    ring=exact(ring,'if legacy_shadow { lighting::eclipse(point, bake.direction(false)) } else { 0. }','0.')
    out+='fn lake(m:&mut Mesh){\n'+lake+ring+'}\n'
    return out
def terrain():
    guard()
    source=root()+'\n#[allow(private_interfaces)]mod cpu{\ninclude!("'+str(T/'scan.rs')+'");\n'+functions()+'\ninclude!("'+str(T/'terrain.rs')+'");\n}\nfn main(){cpu::run()}\n'
    with open('ground_cpu.rs','x')as f:f.write(source)
    compile_tool(Path('ground_cpu.rs'),'ground_cpu')
    store('terrain.sha256')
    print('land frames',len(read('land_count.csv')),'height grid',read('height_crc.csv'))
if __name__=='__main__':terrain()
