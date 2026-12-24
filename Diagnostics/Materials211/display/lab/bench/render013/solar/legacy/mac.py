"""Package an offline Mac reference alongside iPhone 183. Use the original Mac shell."""
from pathlib import Path
import os
import plistlib
import shutil
L,Z,X=(Path(os.environ[v]) for v in ('L','Z','X'))
dst=X/'mac183'
assert not dst.exists()
shutil.copytree(Z,dst)
g=Path('graphics/src')
for f in ['session.rs','gpu.rs','mobile/route.rs']:
    shutil.copy(L/g/f,dst/g/f)
p=dst/g/'gpu.rs'
p.write_text(p.read_text().replace('crate::mobile::survey::','crate::survey::'))
p=dst/g/'lib.rs'
p.write_text(p.read_text()+'''
#[path="mobile/route.rs"]
mod route;
pub mod survey {
    use super::{route,session::Session,capture::Capture,gpu::{Settings,TimeOfDay::*}};
    thread_local! { static EYE: std::cell::Cell<Option<route::Pose>>=std::cell::Cell::new(None); }
    pub fn camera()->Option<(glam::Vec3,glam::Mat4)> {
        EYE.with(|p|p.get().map(|v|v.camera(2853./2007.)))
    }
    pub fn photos()->bool { EYE.with(|p|p.get().is_some()) }
    pub fn photo(id:usize,dir:&std::path::Path) {
        assert!((1..=56).contains(&id));
        let leg=(id-1)%14;
        let t=route::LEGS[leg].photo;
        let time=[Day,Dusk,Sunset,Night][(id-1)/14];
        let mut s=Session::new(10,true);
        route::fly(&mut s,leg,t);
        EYE.with(|p|p.set(Some(route::at(leg,t))));
        let cap=Capture::for_period([1536,1081],1,time);
        cap.shot(&s,Settings{camera:0,fx:true,economy:false,time_of_day:time,..Default::default()},&dir.join(format!("{id:02}.png")));
    }
}
''')
p=dst/g/'main.rs'
p.write_text(p.read_text().replace('fn main() {','''fn main() {
    if std::env::args().nth(1).as_deref()==Some("--duo-photo") {
        let id=std::env::args().nth(2).unwrap().parse().unwrap();
        let folder=std::env::args().nth(3).unwrap();
        sky_arc::survey::photo(id,std::path::Path::new(&folder));
        return;
    }'''))
p=dst/'graphics/Info.plist'
info=plistlib.loads(p.read_bytes())
assert info['CFBundleVersion']=='159'
info.update(CFBundleVersion='183',CFBundleName='SkyArc 159.1')
p.write_bytes(plistlib.dumps(info))
