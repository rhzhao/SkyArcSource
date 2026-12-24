"""Compare the 218 repr(C) field map, five MSL declarations and the byte decoder."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from proof import BASE

HERE = Path(__file__).resolve().parent


def reader(name, folder, digest):
    raw = (BASE / (name + '.sha256')).read_bytes()
    assert sha256(raw).hexdigest() == digest
    hashes = {n:h for h,n in (row.split('  ',1) for row in raw.decode().splitlines())}
    def read(rel):
        data=(BASE / folder / rel).read_bytes()
        assert sha256(data).hexdigest() == hashes[rel]
        print(rel, hashes[rel], flush=True)
        return data
    return read


def run():
    source=reader('218','src218','82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6')
    library=reader('A1','A1','03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513')
    assert len(source('graphics/assets/external-aircraft.rgba8'))==2048*2048*4
    inputs=source('graphics/src/apple/inputs.rs').decode()
    assert 'pub const PAINT_49: u64 = 12;' in inputs
    assert '(slot::PAINT_49, &self.paint49)' in inputs
    assert 'enc.set_fragment_texture(i, Some(t))' in inputs
    scene=source('graphics/src/apple/scene.rs').decode()
    assert 'let data = bytemuck::bytes_of(u);' in scene
    for stage in ['vertex','fragment']:
        assert scene.count(f'e.set_{stage}_bytes(1, data.len() as u64, data.as_ptr().cast());')==1
    frame=source('graphics/src/apple/frame.rs').decode()
    fields=frame.split('struct Uniforms {\n')[1].split('\n}')[0]
    types={'[f32; 16]':'metal::float4x4','[f32; 4]':'metal::float4','[[f32; 4]; 3]':'type_6'}
    expected=[]
    for line in fields.splitlines():
        key,ty=re.fullmatch(r'    pub (\w+): (.*),',line).groups()
        expected.append('    '+types[ty]+' '+key+';')
    for lib in ('hardware','daylight','clear_dusk','nocturnal','night'):
        msl=library(lib+'.metal').decode()
        assert 'struct type_6 {\n    metal::float4 inner[3];\n};' in msl
        assert msl.split('struct Globals {\n')[1].split('\n};')[0].splitlines()==expected
    # The test addresses fields by name, independently of bound.rs offsets.
    rust='#[repr(C)]\nstruct Uniforms {\n'+fields+'\n}\n'+r'''
#[test]
fn layout_218() {
    use std::mem::{size_of,offset_of};
    assert_eq!(size_of::<Uniforms>(),bound::SIZE);
    let mut bytes=[0;bound::SIZE];
    macro_rules! set {
        ($field:ident,$i:expr,$val:expr) => {{
            let pos=offset_of!(Uniforms,$field)+4*$i;
            bytes[pos..pos+4].copy_from_slice(&($val as f32).to_le_bytes());
            println!("{}[{}] = byte {}",stringify!($field),$i,pos);
        }};
    }
    set!(eye,0,2); set!(eye,1,3); set!(eye,2,6); set!(origin,3,8);
    set!(sun,1,9); set!(sun,3,10); set!(controls,3,11); set!(gear,3,99);
    set!(flap,3,12); set!(power,3,13); set!(seat,2,14); set!(seat,3,15);
    set!(pulse,0,16); set!(pulse,1,17); set!(optics,0,18); set!(canopy_origin,2,19);
    let key=bound::UploadKey {generation:22,storage:Storage{id:5,incarnation:1,revision:4},offset:0,slot:1};
    let p=Upload::capture(key,&bytes,&bytes).unwrap().decode(22).unwrap();
    assert_eq!([p.eye_len,p.origin_w,p.sun_y,p.sun_w,p.gear,p.flap_w,p.power_w,p.seat_z,
        p.seat_w,p.pulse[0],p.pulse[1],p.optics_x,p.canopy_origin_z],
        [7.,8.,9.,10.,11.,12.,13.,14.,15.,16.,17.,18.,19.]);
}
'''
    temp=HERE.parent/'tmp/layout'
    temp.mkdir(exist_ok=True,parents=True)
    for name in ('bound.rs','guards.rs'):
        (temp/name).write_bytes((HERE/name).read_bytes())
    unit=temp/'layout.rs'
    unit.write_text((HERE/'selector.rs').read_text()+rust)
    rustc=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc')
    subprocess.run([rustc,'--edition','2021','--test','-D','warnings',unit,'-o',temp/'cases'],check=True)
    subprocess.run([temp/'cases','--nocapture','--exact','layout_218'],check=True)


if __name__=='__main__':
    run()
