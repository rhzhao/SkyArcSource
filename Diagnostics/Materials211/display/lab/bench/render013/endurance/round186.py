sub(t,'b"AFGHSTU"','b"ANVC"')
sub(n,'    fs::write(dir.join("post.metal")',r'''    let w=scene(true);
    let is_night="fn at_night()->bool {return g.sun.w==0.;}";
    assert_eq!(w.matches(is_night).count(),1);
    let night=w.replace(is_night,"fn at_night()->bool {return true;}");
    fs::write(dir.join("night.metal"), compile(&night,true)).unwrap();
    let old="let ridge=mix(grass*trees,crags(p,scale)*(.65+.48*v+.31*c),rock);";
    assert_eq!(w.matches(old).count(),1);
    let crag=w.replace(old,"var ridge=grass*trees; if rock>0. {ridge=mix(ridge,crags(p,scale)*(.65+.48*v+.31*c),rock);}");
    fs::write(dir.join("crag.metal"), compile(&crag,true)).unwrap();
    fs::write(dir.join("post.metal")''')
sub(s,'    inputs: Inputs,','''    inputs: Inputs,
    nocturnal: Programs,
    crag: Programs,
    cards: Buffer,''')
sub(s,'            inputs,','''            inputs,
            nocturnal:Programs::compile(d,true,include_str!(concat!(env!("OUT_DIR"),"/night.metal")))?,
            crag:Programs::compile(d,true,include_str!(concat!(env!("OUT_DIR"),"/crag.metal")))?,
            cards:buffer(d,bytemuck::cast_slice(&[0u16,1,2,0,2,5,6,7,8,6,8,11,12,13,14,12,14,17,18,19,20,18,20,23])).ok_or("card indices")?,''')
sub(s,'        let clip = planes(v.vp);','''        let arm=self.urban_arm;
        if arm!=b'A' { assert!(hardware.is_some() && !map && v.quality==1 && u.optics[0]==1.); }
        let pipes=match arm {
            b'N'=>{assert!(night && u.sun[3]==0.); &self.nocturnal},
            b'C'=>&self.crag,
            _=>pipes,
        };
        let clip = planes(v.vp);''')
sub(s,'            e.draw_primitives_instanced(TRI, 0, 24, a.length() / 44);','''            if arm==b'V' { e.draw_indexed_primitives_instanced(TRI,24,MTLIndexType::UInt16,&self.cards,0,a.length()/44); }
            else { e.draw_primitives_instanced(TRI,0,24,a.length()/44); }''')
sub(s,'m.grove(e, tile, absolute);',"m.grove(e, tile, absolute,(arm==b'V').then_some(&self.cards));")
sub(g,'tile: &Tile, eye: Vec3) {','tile: &Tile, eye: Vec3, cards:Option<&Buffer>) {')
sub(g,'        enc.draw_primitives_instanced(\n            MTLPrimitiveType::Triangle,\n            u64::from(vertices.start),','''        if let Some(indices)=cards {
            assert_eq!(vertices.start,0);
            enc.draw_indexed_primitives_instanced(MTLPrimitiveType::Triangle,vertices.len() as u64,MTLIndexType::UInt16,indices,0,instances.len() as u64);
            return;
        }
        enc.draw_primitives_instanced(
            MTLPrimitiveType::Triangle,
            u64::from(vertices.start),''')
