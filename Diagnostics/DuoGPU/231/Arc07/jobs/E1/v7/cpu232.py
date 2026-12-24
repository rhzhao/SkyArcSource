"""Isolated rustc checks only. Never builds or boots an application."""
from pathlib import Path
import subprocess
import json
import csv
import hashlib
import runpy
import difflib
import os
import sys
import assemble232 as a

HERE=Path(__file__).resolve().parent
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
B=O/'work/f230'
A=B/'graphics/src/apple'
TOOL=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
TOOLS=TOOL/'rustup/toolchains/stable-aarch64-apple-darwin/bin'
DEPS=O/'target/native-59dcefd38164d31528e3/release/build'
H=Path('/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230')
os.environ.update(TMPDIR=str(HERE/'tmp'), PYTHONDONTWRITEBYTECODE='1',CARGO_NET_OFFLINE='true')

def lib(name,stamp):
    return DEPS/name/stamp/'out'/f'lib{name}-{stamp}.rlib'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def extract(s,b,e):
    i=s.index(b)
    return s[i:s.index(e,i)]

def assembly(out):
    diff=[]
    meta={}
    for rel in a.PIN:
        source=(B/rel).read_text()
        patched=a.patch(source,rel)
        assert patched==a.patch(source,rel)
        assert patched!=source
        dest=out/Path(rel).name
        dest.write_text(patched)
        meta[rel]={'input':digest(B/rel),'output':digest(dest)}
        diff+=difflib.unified_diff(source.splitlines(True),patched.splitlines(True),'a/'+rel,'b/'+rel)
        if rel.endswith('.rs'):
            subprocess.run([TOOLS/'rustfmt','--edition','2021','--config','skip_children=true',
                            '--emit','stdout',dest],stdout=subprocess.DEVNULL,check=True)
    (out/'capture232.diff').write_text(''.join(diff))
    (out/'assembly.json').write_text(json.dumps(meta,indent=2))
    original=(B/'graphics/lab219_build.rs').read_text()
    old=original[original.index('// --- SHA-256'):]
    new=(HERE/'sha232.rs').read_text()
    assert extract(old,'    let mut w =','    h.iter().map')==extract(new,'    let mut w =','    h\n}')
    (out/'legacy_sha.rs').write_text(old)
    (out/'bypass_guard.rs').write_text((HERE/'bypass_guard.rs').read_text())
    (out/'guard_generated.rs').write_text(a.template('guard232.rs','FN'))
    (out/'guard_test.rs').write_text((HERE/'guard_test.rs').read_text().replace('../../sha232.rs',str(HERE/'sha232.rs')))
    subprocess.run([TOOLS/'rustc','--edition=2021','--test',out/'guard_test.rs','-o',out/'guard_test'],check=True)
    check=subprocess.check_output([out/'guard_test'],text=True)
    (out/'rust-tests.log').write_text(check)
    print(check,flush=True)

def cpu_route(out):
    route=(A/'route.rs').read_text()
    n=(A/'route/nora.rs').read_text()
    frame=(A/'frame.rs').read_text()
    solar=(B/'graphics/src/world/lighting/period.rs').read_text()
    source = ('use glam::{Vec3,Quat,Mat4};\n'
            + extract(route,'#[derive(Clone, Copy)]\npub struct Pose','fn smooth(')
            + extract(n,'pub const LEAD:','#[test]')
            + extract(n,'pub fn marker(','pub fn fly(')
            + '''
#[derive(Clone, Copy)]
struct Uniforms {
    vp:[f32;16], inv:[f32;16], eye:[f32;4], origin:[f32;4],
}
'''
            + '\n'.join(x for x in solar.splitlines() if x.startswith(('pub(crate) const DAY_SUN:', 'pub(crate) const LOW_SUN:')))+'\n'
            + extract(frame,'fn light(sun:', '#[allow(clippy::too_many_arguments)]')
            + extract(frame,'pub(super) fn leaf_center(', '#[test]').replace('pub(super) ','')
            + extract(frame,'impl Uniforms {','#[cfg(test)]\nmod tests')
            + '''
fn main(){
    for j in 0..690 {
        let local=frame_time(j);
        let ticks=((local+LEAD)*120.).round() as u32;
        let p=at(ticks as f32 /120. - LEAD);
        let (eye,vp)=camera(p,2853./2007.);
        let u=Uniforms{
            vp:vp.to_cols_array(),inv:vp.inverse().to_cols_array(),
            eye:eye.extend((2+ticks) as f32/120.).to_array(),
            origin:p.p.extend(0.).to_array(),
        };
        let mut words=vec![local.to_bits(),marker(local) as u32];
        for x in [u,u.mirror()] {
            for a in [&x.vp[..],&x.inv[..],&x.eye[..],&x.origin[..]] {
                words.extend(a.iter().map(|x| x.to_bits()));
            }
        }
        words.extend(Mat4::from_quat(p.q).to_cols_array().map(f32::to_bits));
        words.extend(p.v.normalize_or_zero().extend(0.).to_array().map(f32::to_bits));
        for (axis,power,step) in [(DAY_SUN,1.,12.), (LOW_SUN,0.24,120.)] {
            let sun=Vec3::from_array(axis).normalize();
            words.extend(sun.extend(power).to_array().map(f32::to_bits));
            words.extend(light(sun).to_cols_array().map(f32::to_bits));
            words.extend(district(sun,p.p,p.p).to_cols_array().map(f32::to_bits));
            words.extend(leaf_center(sun,p.p+eye,step).map(f32::to_bits));
        }
        println!("{:?}",words);
    }
}
''')
    (out/'camera_cpu.rs').write_text(source)
    subprocess.run([TOOLS/'rustc','--edition=2021',out/'camera_cpu.rs','--extern',
                    'glam='+str(lib('glam','a9b74585eb23c0a3')),'-o',out/'camera_cpu'],check=True)
    data=subprocess.check_output([out/'camera_cpu'],text=True)
    (out/'camera_cpu.jsonl').write_text(data)
    rows=[json.loads(x) for x in data.splitlines()]
    assert len(rows)==690
    v=runpy.run_path(str(out/'duo-nora.py'))
    old=O/'runs/r6-day-F/data'
    trace=list(csv.DictReader((old/'nora.csv').open()))
    errors=[]
    for j,(row,words) in enumerate(zip(trace,rows)):
        i=j-60
        assert words[0]==v['f32bits232'](i/30)
        assert f"{words[1]:02}"==row['id']
        main,mirror=[v['floats232'](w,192) for w in both(words)]
        try:v['camera232'](main,mirror,i,row)
        except ValueError as e:errors.append(str(e))
    spec=list(csv.DictReader((H/'capture-manifest-spec.csv').open()))
    expected=[dict(formal_index=str(i),serial=str(s),nominal_seconds=f'{i/30:.5f}',
                   expected_marker=f'{k:02}',fixed_image=next((x for x in files if x.startswith('Nora-')),''),
                   motion_image=next((x for x in files if x.startswith('Motion/')),''))
              for i,s,k,files in v['expected232'](0)]
    assert spec==expected
    stats=dict(scope='CPU reference only',rows=len(rows),manifest=len(spec),
               reference_nora=digest(old/'nora.csv'),manifest_source=digest(H/'capture-manifest-spec.csv'),
               source=digest(out/'camera_cpu.rs'),errors=errors,camera_sha=digest(out/'camera_cpu.jsonl'))
    (out/'cpu-summary.json').write_text(json.dumps(stats,indent=2))
    print('Independent reference',len(rows),'poses,',len(spec),'readbacks,',len(errors),'errors',errors[:4])
    assert not errors

def both(row,period=0):
    import struct
    def bit(x): return struct.unpack("<I",struct.pack("<f",x))[0]
    result=[]
    for j in [2,42]:
        bits=[0]*192
        bits[:32]=row[j:j+32]
        bits[32:48]=row[82:98]
        bits[80:88]=row[j+32:j+40]
        start=102+period*40
        bits[116:120]=row[98:102]
        bits[88:92]=row[start:start+4]
        bits[48:80]=row[start+4:start+36]
        bits[188:192]=row[start+36:start+40]
        for j,x in [(112,1536),(113,1081),(114,1),(145,1.26),(146,-3.51),
                    (172,1),(173,1),(179,1),(180,663106)]:
            bits[j]=bit(x)
        assert len(bits)==192
        result.append(bits)
    return result

def run(name):
    assert name.isalnum() and Path.cwd().samefile(HERE)
    out=HERE/'samples'/name
    out.mkdir(parents=True,exist_ok=False)
    assembly(out)
    cpu_route(out)
    import traffic232
    traffic232.reference(out)

if __name__=='__main__': run(sys.argv[1])
