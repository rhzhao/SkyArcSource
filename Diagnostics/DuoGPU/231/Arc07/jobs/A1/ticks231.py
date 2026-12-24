#!/usr/bin/env python3
"""Prepare a complete 120 Hz table *without reading any trial or telemetry*.
Uses standalone rustc and one pre-existing glam rlib, never builds the app."""
from pathlib import Path
import hashlib,os,subprocess,sys
HERE=Path(__file__).resolve().parent
D=HERE.parent.parent
OLD=D.parents[1]/'228/F406/jobs/D1'
TOOL=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
RUST=TOOL/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
GLAM=TOOL/'target/release/build/glam/a9b74585eb23c0a3/out/libglam-a9b74585eb23c0a3.rlib'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(x,msg):
    if not x: raise ValueError(msg)
def pinned(p,h):
    require(sha(p)==h,str(p))
    return p.read_text()
def main():
    require(str(D)=='/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07','A1 location')
    os.chdir(HERE)
    tmp=HERE/'tmp'
    tmp.mkdir(exist_ok=True)
    os.environ.update(TMPDIR=str(tmp),CLANG_MODULE_CACHE_PATH=str(tmp/'clang'),PYTHONDONTWRITEBYTECODE='1')
    src=D/'work/f231/graphics/src/apple'
    nora=pinned(src/'route/nora.rs','839a09f55e9a00cda46158e625908d022d5d803f7495ce7620b86f6e5ca4677b')
    scene=pinned(src/'scene.rs','751ad00f55698ea25baa02576b9293b2422ed45693e1ed66bdb49ff7dc5a580a')
    tiles=pinned(OLD/'tiles.csv','105a13d8c6d7cd3d569ebbb281abba852d717ec7de36eaac543f31fc01fba894')
    require('let ticks = ((t + LEAD) * 120.).round() as u32;' in nora and 'at(ticks as f32 / 120. - LEAD)' in nora,'changed tick')
    require(sha(GLAM)=='431db5487ab64c8611e1dad351884ccd0e8e0fe764554fe30c5357b67a9d308a','glam')
    require('1.100.1' in subprocess.check_output([str(RUST),'--version'],text=True),'compiler')
    # Frozen math and frustum/range closures from f231. No metal or app code.
    model=r'''use glam::{Vec3,Vec4,Quat,Mat4};
use std::io::{self,BufRead};
#[derive(Clone,Copy)]
pub struct Pose {pub p:Vec3,pub v:Vec3,pub q:Quat,pub bank:f32,pub pitch:f32,pub yaw:f32}
struct Tile {center:Vec3,radius:f32,reach:f32}
'''+nora[nora.index('pub const LEAD:'):nora.index('pub const PHOTOS:')]+nora[nora.index('type Knot ='):nora.index('pub fn fly(')]
    model+=scene[scene.index('fn planes(vp: Mat4)'):scene.index('fn send(')]
    model+='''
fn main() {
    let mut tiles=Vec::new();
    for line in io::stdin().lock().lines().skip(1) {
        let row=line.unwrap(); let f=row.split(',').collect::<Vec<_>>();
        let val=|i:usize|f[i].parse::<f32>().unwrap();
        tiles.push(Tile{center:Vec3::new(val(4),val(5),val(6)),radius:val(7),reach:val(8)});
    }
    assert_eq!(tiles.len(),455);
    println!("tick,x,y,z,cx,cy,cz,mask455_le");
    for tick in 0u32..=2760 {
        let s=at(tick as f32/120.-LEAD);
        let (eye,vp)=camera(s,2853./2007.);
        let clip=planes(vp);
        let absolute=s.p+eye;
        let cutoff=f32::INFINITY;
        let detail=1.0;
'''+scene[scene.index('        let visible = |sides:'):scene.index('        let proxy = if quad')]+'''
        let mut mask=[0u8;57];
        for (i,t) in tiles.iter().enumerate() {
            if visible(&clip,t) && range(t,detail) {mask[i/8]|=1<<(i%8);}
        }
        print!("{tick},{:.9},{:.9},{:.9},{:.9},{:.9},{:.9},",s.p.x,s.p.y,s.p.z,absolute.x,absolute.y,absolute.z);
        for b in mask {print!("{b:02x}");}
        println!();
    }
}
'''
    Path('ticks231.rs').write_text(model)
    binary=tmp/'ticks231'
    subprocess.run([str(RUST),'--edition=2021','-O','--extern',f'glam={GLAM}','ticks231.rs','-o',str(binary)],check=True)
    result=subprocess.check_output([str(binary)],input=tiles.encode())
    require(len(result.splitlines())==2762,'tick count')
    dest=Path('ticks231.csv')
    if dest.exists(): require(result==dest.read_bytes(),'refuse changed tick model')
    else: dest.write_bytes(result)
    print('231 exact host model',sha(dest))
if __name__=='__main__': main()
