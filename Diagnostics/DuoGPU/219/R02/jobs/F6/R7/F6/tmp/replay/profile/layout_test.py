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
    pipeline=source('graphics/src/apple/pipeline.rs').decode()
    assert 'shadow: pipe("shadow_vs", "")?' in pipeline
    assert 'solar: rt.then(|| pipe("sky_vs", "solar_depth")).transpose()?' in pipeline
    for piece in ['Some(self.jet_depth(&u))','(5, self.jet_depth(u))','let rev = u.mirror();',
                  'self.bind(e, &rev, t);','let e = pass("Survey and flight"']:
        print('scene.rs',scene[:scene.index(piece)].count('\n')+1,piece)
    main=scene.index('self.bind(e, &u, t);',scene.index('let e = pass("Survey and flight"'))
    print('scene.rs',scene[:main].count('\n')+1,'main bind')
    caster=scene.index('Some(self.jet_depth(&u))')
    assert caster < scene.index('let rev = u.mirror();') < scene.index('self.bind(e, &rev, t);') < main
    assert not re.search(r'&mut u\b|\bu\.[\w\[\]]+\s*=(?!=)',scene[caster:main])
    jet=scene[scene.index('    fn jet_depth('):scene.index('    fn bind(&self, e: &Encoder')]
    mirror=frame.split('pub fn mirror(&self) -> Self {')[1].split('\n    }')[0]
    assert re.findall(r'rev\.(\w+)(?:\[\d+\])? =',mirror)==['vp','inv','eye','origin']
    assert 'let mut rev = *self;' in mirror and 'let y = self.origin[1];' in mirror
    assert not re.search(r'\bu\.(vp|inv|eye|origin)\b',jet)
    # Retain the actual copied values and scalar mutations. Only the two
    # matrix assignments, which jet_depth does not read, are omitted.
    scalar=mirror[mirror.index('        rev.eye[1] ='):]
    print('frame.rs mirror copies then writes vp, inv, eye.y, origin.w only')
    print('frozen jet_depth inputs',re.findall(r'u\.(\w+\[\d+\])',jet))
    import sys
    sys.path.insert(0,str(HERE.parent))
    import patch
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
        assert msl.count('[[texture(12)]]')==msl.count('optional_skin.sample(')==2
        for entry in ('air_fs','skin_fs'):
            code=patch.block(msl,entry)
            assert code.count('[[texture(12)]]')==code.count('optional_skin.sample(')==1
        for entry in ('shadow_vs','solar_depth'):
            code=patch.block(msl,entry)
            assert '[[texture(12)]]' not in code and 'optional_skin' not in code
        print(lib,'texture 12 only air_fs and skin_fs, absent in shadow_vs and solar_depth',flush=True)
    # The test addresses fields by name, independently of bound.rs offsets.
    rust='#[derive(Default,Clone,Copy)]\n#[repr(C)]\nstruct Uniforms {\n'+fields+'\n}\n'+r'''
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
    rust+='\ntype Texture = DepthKey;\nstruct Scene { shadow:Texture, landing_depth:Option<Texture> }\n'
    rust+='impl Scene {\n'+jet+'}\n'
    rust+='impl Uniforms { fn mirror_fields(&self)->Self { let y=self.origin[1]; let mut rev=*self;\n'+scalar+'\n}}\n'
    selector=(HERE/'selector.rs').read_text().rstrip()
    assert selector.endswith('}')
    unit.write_text(selector[:-1]+'\n'+(HERE/'depth_cases.rs').read_text()+'\n}\n'+rust)
    rustc=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc')
    subprocess.run([rustc,'--edition','2021','--test','-D','warnings',unit,'-o',temp/'cases'],check=True)
    subprocess.run([temp/'cases','--nocapture','--test-threads','1','--exact','layout_218','tests::mirror_depth_218'],check=True)


if __name__=='__main__':
    run()
