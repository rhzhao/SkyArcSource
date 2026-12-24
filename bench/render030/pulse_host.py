"""Add per-pose counter records in a separate 217 measurement host. No change to WGSL."""
from pathlib import Path
import os
root=Path(os.environ['D'])/'stock/hostshock'
assert Path.cwd()==root
def patch(path,changes):
    f=root/path
    s=f.read_text()
    for old,new in changes:
        assert s.count(old)==1,(old,s.count(old))
        s=s.replace(old,new)
    f.write_text(s)
hook='        if let (Some(layer), Some(bounds)) = (shock, mist) {'
patch('graphics/src/apple/scene.rs',[
('    pub(super) sea_hidden: bool,','    pub(super) sea_hidden: bool,\n    pub(super) pulse_stats: [u32;6],'),
('            sea_hidden: false,','            sea_hidden: false,\n            pulse_stats: [0;6],'),
(hook,'''        let box_px = |[_,_,w,h]:[u32;4]| w*h;
        let area = mist.map(box_px).unwrap_or(0);
        let layer_area = if shock.is_some() {mist.map(|b| box_px(layer_crop(b,t.size))).unwrap_or(0)} else {0};
        self.pulse_stats = [area,layer_area,u.pulse[0].to_bits(),u.pulse[1].to_bits(),u.aero[0].to_bits(),shock.is_some() as u32];
'''+hook)])
patch('bench/render025/replay.rs',[
('let continuous=env::var("M211_FLIGHT").ok();','let continuous=trace.then(||"A".to_string());'),
('assert!(native && trace && matches!', 'assert!(trace && matches!'),
('let stages_run=mode=="stages";','let stages_run=mode=="stages" || trace;'),
('else if stages_run {4}', 'else if stages_run && !trace {4}'),
('        assert!(scene.supports_rt());','''        assert!(scene.supports_rt());
        use super::scene::MistTest;
        let param=env::var("M217_CLOUD").unwrap();
        scene.mist_test=match param.as_str() {
            "normal"=>MistTest::Normal,"clear"=>MistTest::Clear,"direct"=>MistTest::Direct,_=>panic!()
        };
        let mut pulse=fs::File::create(dst.join("pulse.csv")).unwrap();
        writeln!(pulse,"serial,id,ms,mode,scissor_px,layer_px,pulse0,pulse1,aero0,layer,planar").unwrap();'''),
('                                    serial+=1;','''                                    serial+=1;
                                    let [full,layer,a,b,c,active]=scene.pulse_stats;
                                    writeln!(pulse,"{serial},{id:02},{ms},{param},{full},{layer},{},{},{},{active},{}",f32::from_bits(a),f32::from_bits(b),f32::from_bits(c),scene.planar_encoded as u8).unwrap();''')])
