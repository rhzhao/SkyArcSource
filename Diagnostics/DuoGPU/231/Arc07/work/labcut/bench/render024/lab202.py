"""Reproduce the isolated 202 comparison from lab201 + the touchdown freeze."""
import os, sys, shutil
from pathlib import Path
src=Path.cwd()
root=Path(sys.argv[1]).resolve()
assert root.name=='lab202' and 'Diagnostics' in root.parts and not root.exists()
d=root.parent
shutil.copytree(d/'lab201',root,symlinks=True)
ap=Path('graphics/src/apple')
for name in ['graphics/src/world.rs','graphics/shaders','crates/sky-sim/src']:
    p=src/name
    if p.is_dir():shutil.copytree(p, root/name,dirs_exist_ok=True)
    else:shutil.copy2(p,root/name)
def edit(name,*changes):
    p=root/name
    text=p.read_text()
    for old,new in changes:
        assert text.count(old)==1,old
        text=text.replace(old,new)
    p.write_text(text)
edit('platform/Apple/build-native.sh',('CFBundleVersion="201"','CFBundleVersion="202"'))
scene=ap/'scene.rs'
old=(root/scene).read_text()
new=(src/scene).read_text()
for line in ['    shadow: Texture,','            shadow: texture(d, [512; 2], DEPTH, false).ok_or("jet depth")?,','    fn bind(&self, e:']:
    if line.startswith('    fn'):
        block=new[new.index('    fn jet_depth('):new.index(line)]+line
    elif 'texture' in line:
        block=new[new.index(line):new.index('            landing_depth: texture')].rstrip()+'\n'+next(l for l in new.splitlines() if 'landing_depth: texture' in l)
    else: block=line+'\n    landing_depth: Option<Texture>,'
    edit(scene,(line,block))
edit(scene,('(5, &self.shadow),','(5, self.jet_depth(u)),'),('                Some(&self.shadow),','                Some(self.jet_depth(&u)),'),
     ('let eligible = specialized && time==TimeOfDay::Dusk;', 'let eligible = specialized && time==TimeOfDay::Dusk && u.climate[0]==0. && u.atmosphere[0]==0.;'))
base=(d/'octaves.metal').read_text()
cand=(d/'lowdry.metal').read_text()
assert cand==base.replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')
(root/ap/'candidate.metal').write_text(cand)
# Alternate cameras only on separate --landing samples. Never pass these
# captures to the numbered route comparison or the timing reducer.
edit(ap/'mod.rs',('            v.pose = f;','''            v.pose = f;
            if let Some(t) = &self.trial {
                if t.photos && std::env::args().any(|arg|arg=="--landing") {
                    let idx=t.landing_index();
                    let eye=if idx==2 { Vec3::new(-12.,13.,24.) }
                        else if idx==4 { Vec3::new(22.,3.2,-3.) }
                        else { Vec3::new(-22.,3.2,-3.) };
                    let x=match idx { 5=>1276., 6=>1233., _=>1160. };
                    let agl=if idx==8 {5.} else {1.84};
                    v.pose.p=Vec3::new(x,sky_world::relief::surface(x as f64,6370.) as f32+agl,6370.);
                    v.pose.q=glam::Quat::from_rotation_x(if idx==8 {0.08}else{0.});
                    v.pose.v=Vec3::new(0.,0.,-49.);
                    v.pose.power[0]=49.;
                    v.pose.power[3]=agl;
                    v.pose.act[3]=1.;
                    v.pose.wheel=if idx==8 {[0.;4]}else{[0.26,0.16,0.16,(idx as f32)*0.4]};
                    v.eye=eye;
                    v.vp=Mat4::perspective_infinite_reverse_rh(43f32.to_radians(),w/h,0.55)
                       *Mat4::look_at_rh(eye, Vec3::new(0.,-0.35,0.),Vec3::Y);
                }
            }'''))
edit(ap/'trial.rs',('impl Trial {','impl Trial {\n    pub fn landing_index(&self) -> usize { self.id-14 }'),
     ('        if order.is_empty() {','        if args.iter().any(|a|a=="--landing"){ assert!(photos); order.retain(|i| (14..22).contains(i)); }\n        if order.is_empty() {'))
edit('platform/Apple/duo-flight.py',('build==201','build==202'),
     ('    if opts.photo_weather:\n        args', '''    if os.environ.get('LANDING'): args.append('--landing')
    if opts.photo_weather:
        args'''),
     ('    if not ids:', '''    if os.environ.get('LANDING'):
        assert opts.mode=="photos"
        ids=ids[:8]
    if not ids:'''),
     ('dict(arm=ARM,build=build','dict(landing=bool(os.environ.get("LANDING")),arm=ARM,build=build'))
