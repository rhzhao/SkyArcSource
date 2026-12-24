# Included by prepare.py only in the separate 182 checkout.
sub(t,'b"AFGSMBLC"','b"ABCDQR"')
r=apple/'trace.rs'
r.write_text(r.read_text()+Path(__file__).with_name('bounds.rs').read_text())
sub(r,'pub fn sun_bounds(&self, blocks: &mut [[f32; 4]]) {','pub fn sun_bounds(&self, blocks: &mut [[f32; 4]]) -> Vec<u32> {')
sub(r,'let mut bounds = vec![0u16; tops.len()];','let mut bounds = vec![0u16; tops.len()]; let mut roofs=vec![0u32; tops.len()];')
sub(r,'let b = &mut bounds[idx(k, j)];','let roof=&mut roofs[idx(k,j)]; *roof=(*roof).max(roof_code(top)); let b = &mut bounds[idx(k, j)];')
sub(r,'            bounds\n        };','            (bounds,roofs)\n        };')
for x,y in [('day','Day'),('dusk','Dusk'),('bounds','Sunset')]:
    sub(r,f'let {x} = project(TimeOfDay::{y}.sun());',f'let ({x},{x}_roofs) = project(TimeOfDay::{y}.sun());')
sub(r,'for (i, (block, high)) in blocks.iter_mut().zip(bounds).enumerate() {','let mut codes=vec![4095u32;tops.len()]; for (i, (block, high)) in blocks.iter_mut().zip(bounds).enumerate() {')
sub(r,'block[3] += high as f32 * 4096.;\n        }','''block[3] += high as f32 * 4096.;
            if !guard {codes[i]=day_roofs[i] | (dusk_roofs[i]<<4) | (bounds_roofs[i]<<8);}
        }
        codes''')
sub(r,'b.sun_bounds(&mut headers);','''let codes=b.sun_bounds(&mut headers); let mut tight=headers.clone(); b.refined(&mut tight);''')
sub(r,'assert!(p.y < ceiling as f32 - 8.);','''assert!(p.y < ceiling as f32 - 8.);
                let i=cell(p.x)+768*cell(p.z);
                let code=(codes[i]>>(4*time as u32))&15;
                assert!((1..15).contains(&code));
                assert!(n as f32*0.1<=((1u32<<code)as f32-p.y+1.)/sun.y);
                let word=tight[i][if time==TimeOfDay::Sunset {3}else{2}] as u32;
                let limit=if time==TimeOfDay::Day {word&4095}else{word>>12};
                assert!(p.y < limit as f32-8.);''')
sub(n,'    fs::write(dir.join("post.metal")',r'''    let input=scene(true);
    let from="let first=nativeAny(p,ray,limit,.58);";
    // Send the shorter bound only to the first hardware query. A miss
    // still returns the original 1150 m. The fade and closest-hit query
    // keep exactly the original interval.
    let bounded=input.replace("let blocker=city_query(p+vec3f(0.,.12,0.),g.sun.xyz,limit,true);",r#"
     let slot=select(select(4u,0u,g.sun.w>.5),8u,sunset());
     let code=(u32(bounds.y)>>slot)&15u;
     let farRoof=f32(1u<<code);
     let endRange=select(limit,min(limit,max(1.,(farRoof-p.y+1.)/max(.001,g.sun.y))),code>0u && code<15u && p.y>= -7.);
     let blocker=city_query(p+vec3f(0.,.12,0.),g.sun.xyz,endRange,true);"#)
      .replace("let miss=CityHit(limit,vec3f(0.),vec4f(0.));","let miss=CityHit(select(limit,1150.,shadow),vec3f(0.),vec4f(0.));")
      .replace("if first.x<=.84*limit","if first.x<=.84*1150.")
      .replace("let closest=nativeHit(p,ray,limit,.58);","let closest=nativeHit(p,ray,1150.,.58);");
    assert!(bounded.contains(from) && bounded.contains("endRange,true)") && bounded.contains("select(limit,1150.,shadow)") && bounded.contains("first.x<=.84*1150.") && bounded.contains("nativeHit(p,ray,1150.,.58)"));
    fs::write(dir.join("reach.metal"),compile(&bounded,true)).unwrap();
    let prepared=input.replace("g.optics.x","1.").replace("g.optics.y","1.").replace("g.origin.w","0.");
    fs::write(dir.join("primary.metal"),compile(&prepared,true)).unwrap();
    fs::write(dir.join("post.metal")''')
sub(p,'    fn compile(d: &DeviceRef, rt: bool, src: &str)', '    pub(super) fn compile(d: &DeviceRef, rt: bool, src: &str)')
sub(s,'    inputs: Inputs,','''    inputs: Inputs,
    alternatives: [Buffer;3],
    bounded: Programs,
    primary: Programs,''')
sub(s,'            b.sun_bounds(&mut blocks);','''            codes = b.sun_bounds(&mut blocks);
            let mut tmp=blocks.clone();
            b.refined(&mut tmp);
            refined=Some(buffer(d,bytemuck::cast_slice(&tmp)).ok_or("grid C")?);''')
sub(s,'        let block_count = blocks.len();','''        let block_count = blocks.len();
        let mut codes=Vec::new(); let mut refined=None;''')
sub(s,'        drop(blocks);','''        let mut tmp=blocks.clone();
        for (h,code) in tmp.iter_mut().zip(codes) { h[3]=((h[3]as u32&!4095)|code)as f32; }
        let reach=buffer(d,bytemuck::cast_slice(&tmp)).ok_or("grid B")?;
        drop(tmp);
        super::trace::compact_streets(&mut blocks);
        let street=buffer(d,bytemuck::cast_slice(&blocks)).ok_or("grid D")?;
        let alternatives=[reach,refined.ok_or("requires hardware")?,street];
        drop(blocks);''')
sub(s,'            inputs,','''            inputs, alternatives,
            bounded:Programs::compile(d,true,include_str!(concat!(env!("OUT_DIR"),"/reach.metal")))?,
            primary:Programs::compile(d,true,include_str!(concat!(env!("OUT_DIR"),"/primary.metal")))?,
''')
sub(s,'        self.bind(e, &u, t);','''        self.bind(e, &u, t);
        let arm=if hardware.is_some() && !map && v.quality==1 && u.optics[..2]==[1.,1.] && u.origin[3]==0. {self.urban_arm} else {b'A'};
        assert!(self.urban_arm==arm,"diagnostic inputs do not match");
        if (b'B'..=b'D').contains(&arm) {
            let grid=&self.alternatives[(arm-b'B')as usize];
            e.set_fragment_buffer(4,Some(grid),0);
        }
        let pipes=if arm==b'B' {&self.bounded} else {pipes};
        let town=if arm==b'R' {&self.primary} else {pipes};
        let ground=if arm==b'Q' {&self.primary} else {pipes};''')
sub(s,'if m.facade { &pipes.facade } else { &pipes.town }','if m.facade { &town.facade } else { &town.town }')
for x in ['land','ridge','grove']:
    sub(s,f'e.set_render_pipeline_state(&pipes.{x});',f'e.set_render_pipeline_state(&ground.{x});')
sub(p,'            Programs::new(&d, true).unwrap();','''            Programs::new(&d, true).unwrap();
            Programs::compile(&d,true,include_str!(concat!(env!("OUT_DIR"),"/primary.metal"))).unwrap();
            Programs::compile(&d,true,include_str!(concat!(env!("OUT_DIR"),"/reach.metal"))).unwrap();''')
