# Isolate the night specialization by receiver. Only this separate diagnostic tree has these switches.
sub(t,'b"AFGHSTU"','b"ABDHKMLJFGTWR"')
sub(n,'    fs::write(dir.join("post.metal")',r'''    let mut w=scene(true);
    let is_night="fn at_night()->bool {return g.sun.w==0.;}";
    assert_eq!(w.matches(is_night).count(),1);
    let night=w.replace(is_night,"fn at_night()->bool {return true;}");
    fs::write(dir.join("night.metal"), compile(&night,true)).unwrap();
    let marker="if at_night(){return tonemap(fog(night_scene(s,p,n,footprint),s.p));}";
    assert_eq!(w.matches(marker).count(),1);
    let first=w.find(marker).unwrap();
    let end=first+w[first..].find("\n}").unwrap();
    assert!(w[first..end].contains("let runway_q="));
    w.replace_range(first..end,"return tonemap(fog(night_scene(s,p,n,footprint),s.p));");
    fs::write(dir.join("local.metal"), compile(&w,true)).unwrap();
    fs::write(dir.join("post.metal")''')
sub(s,'    inputs: Inputs,','''    inputs: Inputs,
    nocturnal: Programs,
    local: Programs,''')
sub(s,'            inputs,','''            inputs,
            nocturnal:Programs::compile(d,true,include_str!(concat!(env!("OUT_DIR"),"/night.metal")))?,
            local:Programs::compile(d,true,include_str!(concat!(env!("OUT_DIR"),"/local.metal")))?,''')
sub(s,'        let clip = planes(v.vp);','''        let arm=self.urban_arm;
        if arm!=b'A' { assert!(night && u.sun[3]==0. && hardware.is_some() && !map && v.quality==1 && u.optics[0]==1.); }
        let choose=|mask:&[u8]| if mask.contains(&arm) {&self.nocturnal} else {pipes};
        let surface=|mask:&[u8]| if b"LR".contains(&arm) {&self.local} else {choose(mask)};
        let clip = planes(v.vp);''')
sub(s,'            for m in &self.city {\n                let (opaque, clipped)', '''            let mirror=if arm==b'R' {&self.local} else {choose(b"M")};
            for m in &self.city {
                let pipes=mirror;
                let (opaque, clipped)''')
sub(s,'                    &pipes.ridge,\n                    &pipes.mirror_ridge,','''                    &choose(b"M").ridge,
                    &choose(b"M").mirror_ridge,''')
sub(s,'if m.facade { &pipes.facade } else { &pipes.town }','if m.facade { &surface(b"BFJW").facade } else { &surface(b"BTJW").town }')
sub(s,'e.set_render_pipeline_state(&pipes.ridge);','e.set_render_pipeline_state(&choose(b"DJ").ridge);')
sub(s,'e.set_render_pipeline_state(&pipes.land);','e.set_render_pipeline_state(&surface(b"DGJW").land);')
sub(s,'e.set_render_pipeline_state(&pipes.grove);','e.set_render_pipeline_state(&choose(b"HJ").grove);')
sub(s,'e.set_render_pipeline_state(&pipes.sea);','e.set_render_pipeline_state(&choose(b"K").sea);')
