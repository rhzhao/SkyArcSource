"""Strict CPU-only snapshot reader. No renderer build. No GPU symbols."""
from replay4 import *
from terrain import src,exact,piece,WROOT
import re
def source():
    base=B/'src'
    w=base/'world'
    def unit(p):
        p=base/p
        text=src(p)
        def inc(match):
            q=(p.parent/match[1]).resolve();digest(q)
            return 'include_bytes!("'+str(q)+'")'
        text=re.sub(r'include_bytes!\("([^"]+)"\)',inc,text)
        text=re.sub(r'(?m)^//!','//',text)
        return text
    s=src(T/'proof/grove_cpu.rs')
    s=s[:s.index('mod cov{')]
    s=exact(s,piece(s,'fn detailed(id:', 'fn eastern_water('),'')
    s=exact(s,piece(s,'const DISTANCES:', 'fn lake('),'')
    s=exact(s,'#[allow(private_interfaces)]mod cpu{',piece(src(WROOT/'lib.rs'),'pub const FIELD:','#[test]')+'\n#[allow(private_interfaces)]mod cpu{')
    w0=src(base/'world.rs')
    s+=piece(w0,'struct Dice(u32);','impl Mesh {\n    pub(crate) fn face')
    s+=piece(w0,'fn bed(x:','fn terrain_vertex(')
    s+=next(x for x in w0.splitlines()if x.startswith('const APRON_CONCRETE:'))+'\n'
    other=src(T/'proof/other_cpu.rs')
    s+=piece(other,'impl Mesh {','pub(super) fn port_clear(')
    s+=piece(other,'const JET:', 'include!("'+str(T/'other.rs'))
    s+=piece(src(T/'other.rs'),'fn body(','fn parts(')
    dec=piece(w0,'pub fn decode(data:','pub mod water;')
    dec=exact(dec,piece(dec,'        if part == 2 {','        let nv ='),'')
    s+=dec
    s+='impl Mesh{fn day_site(&mut self,_a:usize,_b:&str,_c:Vec3,_d:u32){}}\n'
    s+='mod expansion{use super::{Mesh,Vec3,Vertex};'+piece(unit('world/expansion.rs'),'type Finish =','fn triangle(')+'}\n'
    for name in ('fleet','lodge','airfield','skerries','coral','canoes'):
        loc=unit('world/'+name+'.rs')
        if name=='fleet':loc=exact(loc,'if self.atlas.is_some()','if true')
        if name=='lodge':loc=exact(loc,'mod cable;','mod cable{'+unit('world/lodge/cable.rs')+'}\n')
        if name=='airfield':
            extra=unit('world/airfield/concourse.rs').replace('crate::world::APRON_CONCRETE','super::super::APRON_CONCRETE')
            loc=exact(loc,'mod concourse;','mod concourse{'+extra+'}\n')
        s+='mod '+name+'{'+('use crate as sky_world;' if name in ('airfield','skerries')else '')+loc+'}\n'
    harbour=unit('harbour.rs').replace('crate::world::{Mesh, Vertex}', 'super::{Mesh, Vertex}')
    marina=unit('harbour/marina.rs').replace('crate::world::{decode, Mesh, Vertex}', 'super::super::{decode, Mesh, Vertex}')
    harbour=exact(harbour,'mod marina;','mod marina{'+marina+'}\n')
    s+='mod harbour{use crate as sky_world;'+harbour+'}\n'
    for p in (B/'assets/traffic.bin',B/'assets/arc09.mesh',B/'assets/outfit.mesh',B/'assets/atlas152/fused.z'):digest(p)
    s+='const DATA:&str="'+str(M/'i02/data')+'";const CARS:&str="'+str(B/'assets/traffic.bin')+'";\n'
    s+=piece(src(Q/'attest.rs'),'#[link(name="System")]','pub fn run(){')
    s+='include!("'+str(Q/'surfaces4.rs')+'");}\nfn main(){cpu::run()}\n'
    return s.replace('bytemuck::pod_read_unaligned','crate::cpu::record')
def go(label):
    guard()
    for sn in LOCK:
        for tag in ('traffic','globals'):digest(M/'i02/data'/f'{sn}-0003-{tag}.bin')
    chosen=Q/'tmp'/('other_'+label+'.rs')
    code=source()
    with chosen.open('x')as f:f.write(code)
    digest(Q/'surfaces4.rs')
    cpu('surfaces',chosen,label)
    bank=M/'i02/fixed.txt';digest(bank)
    raw={line.split('=',1)[0]:line.split('=',1)[1].split(':')for line in bank.read_text().splitlines()if '='in line}
    for r in read('more_bytes.csv'):
        key=r['label'];v=raw[key]
        assert list(r.values())[1:]==v[:5]+[v[7]],key
        print('matched buffers',key)
    for r in read('camera_body.csv'):
        s=int(r['serial']);z=np.fromfile(M/'i02/data'/f'{s}-0003-globals.bin','<f4').reshape(48,4)[8:12]
        assert z.astype('>f4').tobytes().hex()==r['body_hex'],s
    store('surfaces.sha256')
if __name__=='__main__':go(sys.argv[1])
