from pathlib import Path
p=Path('tail_io.rs')
p.write_text(p.read_text().replace('pub(super)','pub(crate)'))
p=Path('mirror/audit.rs')
s=p.read_text()
a=s.index('        let n = self.parents.len();')
b=s.index('        let pixels',a)
s=s[:a]+'''        // Only proposed parents are counted. Kept parents (including odd u16
        // starts) remain accounted for in the original/kept submission lists.
        let n=self.skipped.iter().filter(|&&skip|skip).count();
        if now!=&self.stamp || words.len()!=n+4 || words[0]!=1 || words[n+1..]!=[1,1,2] {
            return Err("stale mirror, missing indexed dry/wet controls or incomplete batch");
        }
'''+s[b:]
a=s.index('        let mut positives = 0;')
b=s.index('    }\n}',a)
s=s[:a]+'''        if words[1..=n].iter().any(|&hits| hits!=0) {
            return Err("mirror winner");
        }
        Ok(n)
'''+s[b:]
s=s.replace('parents.len() > 8189','parents.len() > 8188')
s=s.replace('&[1, 0, 0, 1, 2]', '&[1, 0, 0, 1, 1, 2]')
s=s.replace('            vec![1, 0, 0, 0, 2],','''            vec![1, 0, 0, 0, 1, 2],
            vec![1, 0, 0, 1, 0, 2],
            vec![1, 1, 0, 1, 1, 2],
            vec![1, 0, 0, 1, 1, 1],
            vec![1, 0, 0, 0, 2],''')
s=s.replace('    fn clear_atmosphere()', '''    fn retained_short_never_needs_a_widened_buffer() {
        for start in [44313,48639] {
            let (s,mut p,mut r)=example();
            r[1].page=3;
            r[1].upload=9;
            r[1].ix=start..start+3;
            p[2].draw=r[1].clone();
            let proof=Proof::new(s.clone(),p.clone(),&r,&p[..2],&r[1..]).unwrap();
            assert_eq!(proof.verify(&s,&[1,0,0,1,1,2],&[0;8],&[0;8]),Ok(2));
            assert!(Proof::new(s,p.clone(),&r,&p[2..],&r[..1]).is_err());
        }
    }
    #[test]
    fn clear_atmosphere()''')
p.write_text(s)
p=Path('mirror/mod.rs')
s=p.read_text().replace('pub(super) struct Pending {','''// Owned by the mirror upload, independently of main-view diagnostic arms.
// Upload.vertices/indices are the two immutable shared data addresses.
pub(super) struct Source<'a> {
    pub geometry: &'a Geometry,
    pub indices: &'a BufferRef,
    pub upload: super::mirror_parent::Upload,
}
pub(super) struct Pending {''').replace('    city: &[Geometry],','    pages: &[Source<\'_>],')
s=s.replace('''        let page = city.get(r.page).ok_or("missing page")?;
        if !page.facade
            || page.generation219() != r.upload
            || page.cuts219().is_none()''','''        let src=pages.get(r.page-1).ok_or("missing page")?;
        let page=src.geometry;
        let u=src.upload;
        if !page.facade || u.page!=r.page || u.generation!=r.upload || u.vertices==0 || u.indices==0
            || u.width!=if r.page==3 {2} else {4}
            || u.vertices!=page.v.contents() as usize || u.indices!=src.indices.contents() as usize
            || u.vertex_bytes!=page.v.length() || u.vertex_bytes<24 || u.vertex_bytes%24!=0
            || u.index_bytes!=src.indices.length() || u.index_bytes!=u64::from(page.len)*u64::from(u.width)
            || r.ix.end>page.len''')
s=s.replace('    let words = buffer(d, &vec![0u8; 8 * (proof.parents.len() + 2)])', '''    let n=proof.skipped.iter().filter(|&&s|s).count();
    let vertex=|x:f32,y:f32| [x.to_bits(),(y+4.).to_bits(),0.5f32.to_bits(),
                              u32::from_ne_bytes([0,127,0,33]),0,0];
    let tri=[vertex(-1.,-1.),vertex(3.,-1.),vertex(-1.,3.)];
    let v=buffer(d,bytemuck::cast_slice(&tri)).ok_or("control vertices")?;
    let ix=buffer(d,bytemuck::cast_slice(&[0u32,1,2])).ok_or("control indices")?;
    let mut u=*rev;
    u.origin=[0.,4.,0.,0.];
    u.vp=glam::Mat4::IDENTITY.to_cols_array();
    let words = buffer(d, &vec![0u8; 8 * (n + 4)])''')
a=s.index('    for (i, p) in proof.parents')
b=s.index('    e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);\n    e.end_encoding();',a)
s=s[:a]+'''    for (i,(parent,_)) in proof.parents.iter().zip(&proof.skipped).filter(|(_,skip)|**skip).enumerate(){
        let r=&parent.draw;
        let src=&pages[r.page-1];
        e.set_render_pipeline_state(if r.dry {&pipes.facade}else{&pipes.facade_mirror});
        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting,8*(i as u64+1));
        e.set_vertex_buffer(0,Some(&src.geometry.v),0);
        e.draw_indexed_primitives(MTLPrimitiveType::Triangle,r.ix.len() as u64,MTLIndexType::UInt32,
            src.indices,4*u64::from(r.ix.start));
    }
    // Draw positive controls after the proposals. Private globals only.
    e.set_scissor_rect(MTLScissorRect{x:0,y:0,width:1,height:1});
    e.set_viewport(MTLViewport{originX:0.,originY:0.,width:w as f64,height:h as f64,znear:1.,zfar:1.});
    let bytes=bytemuck::bytes_of(&u);
    e.set_vertex_bytes(1,bytes.len() as u64,bytes.as_ptr().cast());
    e.set_fragment_bytes(1,bytes.len() as u64,bytes.as_ptr().cast());
    e.set_vertex_buffer(0,Some(&v),0);
    for (i,pipe) in [&pipes.facade,&pipes.facade_mirror].iter().enumerate(){
        e.set_render_pipeline_state(pipe);
        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting,8*(n+i+1) as u64);
        e.draw_indexed_primitives(MTLPrimitiveType::Triangle,3,MTLIndexType::UInt32,&ix,0);
    }
    control(n+3,2);
'''+s[b:]
s=s.replace('let n = self.proof.parents.len() + 2;', 'let n = self.proof.skipped.iter().filter(|&&s|s).count() + 4;')
p.write_text(s)
