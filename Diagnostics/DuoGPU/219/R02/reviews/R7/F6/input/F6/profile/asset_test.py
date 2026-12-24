"""Build only the frozen mesh decoder/generator, selector and test harness."""
import os
from pathlib import Path
from hashlib import sha256
import subprocess
from proof import BASE

HERE=Path(__file__).resolve().parent

def run():
    temp=HERE.parent/'tmp'
    temp.mkdir(exist_ok=True)
    for name in ('bound.rs','guards.rs'):
        (temp/name).write_bytes((HERE/name).read_bytes())
    manifest=(BASE/'218.sha256').read_bytes()
    assert sha256(manifest).hexdigest()=='82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    hashes={n:h for h,n in (line.split('  ',1) for line in manifest.decode().splitlines())}
    def read(path):
        rel='graphics/'+path
        data=(BASE/'src218'/rel).read_bytes()
        assert sha256(data).hexdigest()==hashes[rel]
        print(rel,hashes[rel],flush=True)
        return data
    for mesh in ('arc09','arc09-lod1','arc49','arc49-lod1','outfit','arc49-outfit'):
        read('assets/'+mesh+'.mesh')
    world=read('src/world.rs').decode()
    quad=read('src/world/quad.rs').decode()
    decoder=world[world.index('pub fn decode('):world.index('pub mod water;')]
    faces=world[world.index('impl Mesh {\n    pub(crate) fn face'):world.index('    // Sort static landmarks')]+'}\n'
    outfit=world[world.index('fn outfit07()'):world.index('/// Complete the trimmed')]
    outfit=outfit.replace('decode(include_bytes!("../assets/outfit.mesh"))','load("outfit")')
    quad=quad.replace('use glam::vec3 as v;', 'use super::v;')
    selector=(HERE/'selector.rs').read_text().rstrip()
    # Append a test inside the private test module. Production logic is unchanged.
    assert selector.endswith('}')
    unit=selector[:-1]+'\n'+(HERE/'asset_cases.rs').read_text()+'\n'+decoder+faces+outfit+'\nmod quad {\n'+quad+'\n}\n}\n'
    source=temp/'mesh_fixture.rs'
    source.write_text(unit)
    rustc=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc')
    subprocess.run([rustc,'--edition','2021','--test',source,'-o',temp/'mesh_fixture'],check=True)
    subprocess.run([temp/'mesh_fixture','--nocapture','--exact','tests::asset_switch'],
                   env=dict(os.environ,F6_MESH=str(BASE/'src218/graphics/assets')),check=True)

if __name__=='__main__':
    run()
