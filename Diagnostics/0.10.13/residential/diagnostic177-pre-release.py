"""Prepare an isolated 177 copy using the verified 175 capture protocol, before release changes."""
from pathlib import Path
from shutil import copyfile, copytree
import sys
root=Path(__file__).resolve().parents[3]
previous,work=map(lambda p: Path(p).resolve(),sys.argv[1:])
assert not (previous/'.git').exists() and not work.exists()
assert str(work).startswith('/Volumes/SkyArcStorage/Diagnostics/')
copytree(previous,work)
def edit(p,*pairs):
    s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1,a
        s=s.replace(a,b)
    p.write_text(s)
apple=work/'graphics/src/apple'
for name in ['urban','geometry','frustum','mod','pipeline','scene','review']:
    rel=f'graphics/src/apple/{name}.rs'
    copyfile(root/rel,work/rel)
copyfile(root/'graphics/native_shaders.rs',work/'graphics/native_shaders.rs')
edit(work/'platform/Apple/build-native.sh',('CFBundleVersion="175"','CFBundleVersion="177"'))
for f in ('graphics/Cargo.toml','Cargo.lock'):
    edit(work/f,('version = "0.10.12"','version = "0.10.13"'))
edit(apple/'trial.rs',('ANTBCZY','AFGSMBL'))
edit(apple/'render.rs',('scene.iso =','scene.urban_arm ='))
edit(apple/'scene.rs',
 ('        let sampler = SamplerDescriptor::new();','''
        let flags=std::env::args().collect::<Vec<_>>();
        let option=|name:&str| flags.windows(2).find(|w| w[0]==name).map_or("",|w|w[1].as_str());
        let mut cache:[Option<super::urban::City>;4]=Default::default();
        if option("--isolate").bytes().chain(option("--flight-arm").bytes()).any(|x|b"FGSM".contains(&x)){
            let lib=super::urban::Libraries::new(d)?;
            for period in 0..4{
                if !option("--shots").is_empty() && !option("--shots").split(',').filter_map(|n| n.parse::<usize>().ok()).any(|n|n>0&&(n-1)/14==period){continue}
                cache[period]=Some(objc::rc::autoreleasepool(||super::urban::City::build(d,&lib,super::urban::TIMES[period]))?);
                eprintln!("ISO prepared {period}");
            }
        }
        let sampler = SamplerDescriptor::new();'''),
 ('specialized:Default::default(),','specialized:cache,'),
 ('        let main=city.filter','''        if b"FGSM".contains(&self.urban_arm) {assert!(city.is_some())}
        let main=city.filter'''),
 ('if self.leaves.as_ref() != Some(&key) {','if self.urban_arm==b\'L\' || self.leaves.as_ref() != Some(&key) {'))
