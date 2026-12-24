"""Isolated after-the-fact diagnostic guard for frozen 222. No edits to a build or job."""
from common import *
import zlib,difflib,shutil
base=D/'packages/dry222a/proof/src'
old=base/'graphics/src/world'
h=D/'jobs/CORE/R4dyn/C05/dynamic/tools/real_test.rs'
assets=base/'graphics/assets/atlas152'
assert sha(old/'dyn219.rs')=='8daa8e52fdceebf617df5447696fa720546f4a1cd3300212367ce0e680512f4a'
assert sha(old/'kovik.rs')=='98a5202d839892332cb540dc01e7847c4486dd952fbdfc5ae864a682f5883ba7'
assert sha(h)=='afb96a7102b09a6d46083f46e51c8da3142580216b1b56930970934f8a9b6873'
assert sha(assets/'06.z')=='4330ae19099b2827cf46577b6de808f6793a6c3e02531fb628192cfbaef204a3'
folder=D/'rolls'/sys.argv[1]
assert folder.parent==D/'rolls' and folder.name.startswith('terrain222')
folder.mkdir();out=folder/'isolated';src=out/'graphics/src/world';src.mkdir(parents=True)
texts={k:(old/k).read_text() for k in ('kovik.rs','dyn219.rs')}
a='super::dyn219::Terrain { ground: sky_world::ground, water: sky_world::water }'
b='super::dyn219::Terrain { ground: sky_world::relief::surface, water: sky_world::water }'
assert texts['kovik.rs'].count(a)==1 and 'sky_world::relief::surface(x.into(), z.into())' in (old.parent/'world.rs').read_text()
new={'kovik.rs':texts['kovik.rs'].replace(a,b),'dyn219.rs':texts['dyn219.rs'].replace('/// [§destination§] with sky_world::ground, frozen as f32 bits; prescan'.replace('§',chr(96)),'/// [§destination§] from the original survey (222). Keep frozen bits; prescan'.replace('§',chr(96))).replace('passed by the caller (sky_world::ground,','passed by the caller (sky_world::relief::surface,')}
# Reject nonfinite input, avoid accepting a corrupt corner via min/max and NaN.
before='    let src = shell_points(&shell, 0., 0.)[..4]'
assert new['dyn219.rs'].count(before)==1
new['dyn219.rs']=new['dyn219.rs'].replace(before,'''    if !xz.iter().all(|d| d.is_finite())
        || !shell_points(&shell, 0., 0.)[..4].iter().all(|&q| g(q).is_finite())
    {
        return Err("source terrain or offset invalid".into());
    }
'''+before).replace('if !pts.iter().all(|&q| dry(q)) {','''if !pts.iter().all(|&q| {
        q.iter().all(|n| n.is_finite()) && g(q).is_finite()
            && (t.water)(f64::from(q[0]), f64::from(q[1])).is_finite() && dry(q)
    }) {''')
delta=[]
for k,v in new.items():
 assert v!=texts[k];(src/k).write_text(v)
 p='graphics/src/world/'+k
 delta+=difflib.unified_diff(texts[k].splitlines(True),v.splitlines(True),'a/'+p,'b/'+p)
(out/'guard.patch').write_text(''.join(delta))
# Replay from a fresh tree with the original files, verifying both directions.
replay=folder/'replay/graphics/src/world';replay.mkdir(parents=True)
for k in new:shutil.copyfile(old/k,replay/k)
for reverse in (False,True):
 subprocess.run(['patch','-s','-p1']+(['-R'] if reverse else [])+['-i',str(out/'guard.patch')],cwd=folder/'replay',check=True)
 assert all((replay/k).read_text()==v for k,v in (texts if reverse else new).items())
raw=folder/'06.bin';raw.write_bytes(zlib.decompress((assets/'06.z').read_bytes()))
env=dict(os.environ,DYN219_RAW06=str(raw),DYN219_LIGHTS06=str(assets/'06.lights'))
suffix=r'''
fn main() {
    let (raw, _) = real();
    let a=terrain();
    let corrected=supervised_terrain();
    assert!(destination(corrected,[0.,0.],&[]).is_ok());
    assert!(destination(corrected,[0.,0.],&[shell_f32()]).is_err());
    assert!(destination(corrected,[f32::NAN,0.],&[]).is_err());
    for bad in [f64::NAN,f64::INFINITY,f64::NEG_INFINITY] {
        let cb: fn(f64,f64)->f64=if bad.is_nan(){|_,_| f64::NAN} else if bad>0. { |_,_| f64::INFINITY } else { |_,_| f64::NEG_INFINITY };
        assert!(destination(Terrain{ground:cb,..corrected},[0.,0.],&[]).is_err());
        assert!(destination(Terrain{water:cb,..corrected},[0.,0.],&[]).is_err());
    }
    for xz in [NEAR,FAR] {
        assert_eq!(destination(a,xz,&[]).unwrap()[1].to_bits(),0);
        let why=destination(corrected,xz,&[]).unwrap_err();
        assert!(why.ends_with("wet"));
        eprintln!("Offset {xz:?}: legacy accepted, corrected {why}");
    }
    let (base,bo,bs,bv)=run(Mode::Base,a,&[],&raw);
    assert!(base.ok);
    for m in [Mode::Base,Mode::Remove,Mode::Move,Mode::Undo,Mode::Redo,Mode::Rebuild,Mode::Paint,Mode::Reject] {
        let (old,of,os,ov)=run(m,a,&[],&raw);
        let (now,nf,ns,nv)=run(m,corrected,&[],&raw);
        assert!(old.ok);
        let denied=matches!(m,Mode::Move|Mode::Undo|Mode::Redo|Mode::Rebuild);
        assert_ne!(denied,now.ok);
        assert_eq!(nv,bv);
        assert_eq!(ov,bv);
        if denied {
            assert!(now.lines.iter().any(|s|s.contains("wet")));
            assert!(nf==bo && ns==bs);
        }else{
            assert!(nf==of && ns==os);
        }
        eprintln!("{m:?}: old_ok={} new_ok={} equals_base={} faces={} shells={}",old.ok,now.ok,nf==bo && ns==bs,nf.len(),ns.len());
    }
}
'''
code='//! Replay of the two terrain callbacks against the frozen 222 packet.\n'+h.read_text().split('#[test]')[0].split('\n',5)[-1].replace('../dyn219.rs','graphics/src/world/dyn219.rs')
code+='\nfn supervised_terrain() -> Terrain { '+b.replace('super::dyn219::','')+' }\n'+suffix
(out/'guard.rs').write_text(code)
lib=folder/'libsky_world.rlib'
cmds=[['rustc','--edition','2021','-O','--crate-type','rlib','--crate-name','sky_world',str(base/'crates/sky-world/src/lib.rs'),'-o',str(lib)],['rustc','--edition','2021','-O','-D','warnings','--extern','sky_world='+str(lib),str(out/'guard.rs'),'-o',str(folder/'test')],[str(folder/'test')]]
for c in cmds[:-1]:subprocess.run(c,check=True)
with (out/'verdict.log').open('x') as f,(out/'events.log').open('x') as g:
 subprocess.run(cmds[-1],check=True,env=env,stdout=g,stderr=f)
assert all((old/k).read_text()==v for k,v in texts.items())
put(out/'receipt.json',dict(commands=cmds,at=now(),compiler=subprocess.check_output(['rustc','-V'],text=True).strip(),inputs={str(p):sha(p) for p in [h,assets/'06.z',assets/'06.lights',old/'kovik.rs',old/'dyn219.rs',raw,K/'siting222.py']},outputs=tree(out),patch_roundtrip=True))
print((out/'verdict.log').read_text())
