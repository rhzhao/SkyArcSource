from pathlib import Path
import re,sys
base=Path(sys.argv[1])/'profile'
p=Path('profile/selector.rs')
s=(base/'selector.rs').read_text()
s,t=s.split('#[cfg(test)]',1)
s=s.replace('pub enum Route','enum Choice').replace('pub fn route(', 'fn decide(').replace('-> Route {','-> Choice {').replace('use Route::*','use Choice::*')
s=s.replace('// Equality must be proved for all three bound resources, not just the model id.','pub mod bound;\nuse bound::{Params, Upload};')
s=s.replace('#[derive(Clone, Copy)]\npub struct RaySet',Path('tmp/paint.txt').read_text()+'\n#[derive(Clone, Copy, PartialEq, Eq)]\npub struct RaySet')
for name in ['FrameSnapshot','DepthBindings']:
    s=s.replace('#[derive(Clone, Copy)]\npub struct '+name,'#[derive(Clone, Copy, PartialEq, Eq)]\npub struct '+name)
s=s.replace('    pub hardware: bool,','    pub hardware: bool,\n    pub paint12: PaintPlan,\n    pub globals: Option<Upload>,')
s=re.sub(r'^    pub \w+: (?:f32|\[f32; 2\]),\n','',s,flags=re.M)
s=s.replace('    mode: Mode,\n}', '    mode: Mode,\n    params: Option<Params>,\n}')
s=s.replace('if f.raster.generation != f.generation','if !f.paint12.valid(f.generation) || f.raster.generation != f.generation')
s=s.replace('fn verify_model(f: &FrameSnapshot)', 'fn verify_model(f: &FrameSnapshot, g: Params)')
i=s.index('    let mode = if mode !=')
j=s.index('// A proof',i)
s=s[:i]+'''    let params = if mode == Mode::Off {
        None
    } else {
        f.globals.as_ref().and_then(|u| u.decode(f.generation)).filter(|&g| verify_model(f,g))
    };
    let mode = if params.is_some() { mode } else { Mode::Off };
    Ok(VerifiedFrame { snapshot: f, mode, params })
}

'''+s[j:]
s=s.replace('    let mode = frame.mode;', '    let mode = frame.mode;\n    let Some(g) = frame.params else { return Choice::Original; };')
fields={'eye_len':320,'origin_w':348,'sun_y':356,'sun_w':364,'gear':380,'flap_w':412,'power_w':428,'seat_z':584,'seat_w':588,'pulse':640,'optics_x':688,'canopy_origin_z':728}
for k in fields:
    s=s.replace('f.'+k,'g.'+k)
s=s[:s.index('// No variant for')]+Path('tmp/route.txt').read_text()
t=t.replace('Route','Choice').replace('route(', 'resolved(')
i=t.index('        FrameSnapshot {')
t=t[:i]+'''        let key=bound::UploadKey {generation,storage:Storage{id:501,incarnation:1,revision:1},offset:0,slot:1};
        let mut upload = Upload::capture(key,&[0;bound::SIZE],&[0;bound::SIZE]).unwrap();
        for (offset,value) in [(688,1.),(320,37.),(356,0.25),(364,1.),(412,if model==Aircraft::Quad {1.} else {0.}),
             (584,if model==Aircraft::Arc49 {-6.0} else {-3.51}),(640,0.007),(380,0.01)] {
            upload.write(offset,value);
        }
        let mut paint12=PaintPlan::new(None);
        if model==Aircraft::Arc49 {
            let approved=paint(generation);
            paint12=PaintPlan::new(Some(approved));
            paint12.record(PaintPass::Main,Some(approved));
        }
        FrameSnapshot {
            globals:Some(upload),paint12,
'''+t[t.index('            generation,',i):]
i=t.index('            optics_x: 1.,')
j=t.index('            depth: DepthBindings',i)
t=t[:i]+t[j:]
t=t[:t.index('            flap_w: if model')]+t[t.index('            camera: 1,'):]
t=t.replace('            pulse: [0.007, 0.],\n            gear: 0.01,\n','')
i=t.index('    fn valid(')
t=t[:i]+'''    fn paint(generation:u64)->PaintKey {
        PaintKey{generation,storage:Storage{id:12,incarnation:3,revision:8},content:[49;32]}
    }
    impl FrameSnapshot {
        fn with(mut self, offset:usize,value:f32)->Self {
            self.globals.as_mut().unwrap().write(offset,value); self
        }
    }
    fn resolved(plan:&VerifiedFrame<'_>, draw:Draw, actual:RangeKey, proof:Option<Proof<'_>>)->Choice {
        let saved=route(plan,draw,actual,proof);
        match saved.lookup(plan,plan.mode,draw,actual,plan.snapshot).unwrap(){
            Lookup::A1Original=>Choice::Original,
            Lookup::ProfileAir{uint_at_index_zero: p}=>Choice::Specialize(match p {
                0=>Profile::Generic,1=>Profile::Arc07Skin,2=>Profile::Arc49Skin,3=>Profile::QuadBody,_=>panic!(),
            })
        }
    }
'''+t[i:]
t=t.replace('let choose = |mode| choose(&f, draw, mode);','''let choose = |mode| {
                let plan=verify_frame(mode,&f).unwrap();
                let saved=route(&plan,draw,f.body,issue(&plan,f.body,valid(f.body)));
                saved.lookup(&plan,mode,draw,f.body,&f).unwrap()
            };''').replace(').lookup(),', '),')
t=t.replace('FrameSnapshot { eye_len: -1., ..f }','f.with(320, f32::INFINITY)')
t=t.replace('pulse: [0., 0.00701],','pulse: 0., pulse_y: 0.00701,')
fields['pulse_y']=644
def update(m):
    items=m[1]
    calls=''
    for k,o in fields.items():
        pattern=r'\b'+k+r':\s*([^,]+),'
        found=re.search(pattern,items)
        if found:
            calls+='.with('+str(o)+','+found[1]+')'
            items=re.sub(pattern,'',items)
    if not calls: return m[0]
    if re.fullmatch(r'\s*\.\.\w+\s*',items):
        return '('+items.strip()[2:]+calls+')'
    return '(FrameSnapshot {'+items+'}'+calls+')'
t=re.sub(r'FrameSnapshot \{([^{}]+)\}',update,t)
def mutate(t):
    for k,o in fields.items():
        t=re.sub(r'(\w+)\.'+k+r' = ([^;]+);',lambda m:m[1]+' = '+m[1]+'.with('+str(o)+','+m[2]+');',t)
    return t
t=mutate(t)
t=t.replace('    use super::*;', '    use super::*;\n    include!("guards.rs");')
p.write_text(s+'#[cfg(test)]'+t)
a=(base/'asset_cases.rs').read_text().replace('Route::','Choice::').replace('route(', 'resolved(')
a=a.replace('geo.eye_len','geo.globals.unwrap().decode(geo.generation).unwrap().eye_len').replace('f.eye_len;', 'f.globals.unwrap().decode(f.generation).unwrap().eye_len;')
a=mutate(a).replace('s.pulse[0] = if shock { 0.007_f32.next_up() } else { 0.007 };','s = s.with(640,if shock { 0.007_f32.next_up() } else { 0.007 });')
a=a.replace('let mut previous = Vec::new();','let mut previous = Vec::new();\n    let mut previous_routes: Vec<Route> = Vec::new();')
a=a.replace('        for old in &previous {','''        for saved in &previous_routes {
            assert_eq!(saved.lookup(vf, Mode::On, draw, f.body, f),Err(Replan));
        }
        let saved=route(vf,draw,f.body,Some(token));
        assert_eq!(saved.lookup(vf,Mode::On,draw,f.body,f),Ok(Lookup::ProfileAir{uint_at_index_zero:profile as u32}));
        previous_routes.push(saved);
        for old in &previous {''').replace('earlier permits','earlier permits and routes')
Path('profile/asset_cases.rs').write_text(a)
p=Path('profile/asset_test.py')
a=(base/'asset_test.py').read_text().replace("    manifest=","    temp.mkdir(exist_ok=True)\n    for name in ('bound.rs','guards.rs'):\n        (temp/name).write_bytes((HERE/name).read_bytes())\n    manifest=")
p.write_text(a)
