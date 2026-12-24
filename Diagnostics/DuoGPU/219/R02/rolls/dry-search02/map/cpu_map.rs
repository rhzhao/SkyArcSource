#[cfg(test)]
#[test]
fn pre_district_geometry_offline() {
    use std::io::Write;
    let m=map_settlements(true,lighting::Bake::Survey,Some(127));
    let target=std::path::PathBuf::from(std::env::var("DRY_EXPORT").unwrap());
    let mut shells=std::io::BufWriter::new(std::fs::File::create_new(target.join("settled.raw")).unwrap());
    let mut triangles=std::io::BufWriter::new(std::fs::File::create_new(target.join("before.raw")).unwrap());
    let mut attachments=std::io::BufWriter::new(std::fs::File::create_new(target.join("extras.raw")).unwrap());
    for s in &m.shells{
        let data=[s.center.x, s.center.y, s.center.z,s.extent.x,s.extent.y,s.extent.z,s.axis.x,s.axis.y,0.,0.,0.,0.];
        shells.write_all(bytemuck::cast_slice(&data)).unwrap();
    }
    for p in &m.street_trees { attachments.write_all(bytemuck::cast_slice(&p.p)).unwrap(); }
    for p in &m.lamps {attachments.write_all(bytemuck::cast_slice(&p.to_array()[0..3])).unwrap();}
    for p in &m.lights {attachments.write_all(bytemuck::cast_slice(&p[0..3])).unwrap();}
    let s=dyn219::shell_f32();
    let mut used=0usize;
    for tri in m.indices.chunks_exact(3) {
        let a=[0,1,2].map(|i|m.vertices[tri[i] as usize].p);
        if [0,2].iter().any(|&axis|a.iter().all(|p|p[axis]<s[axis]-805.)||a.iter().all(|p|p[axis]>s[axis]+805.)) {continue;}
        triangles.write_all(bytemuck::cast_slice(&a)).unwrap();
        used+=1;
    }
    eprintln!("SITES pre-district shells {} trees {} lamps {} lights {} indices {} local triangles {}",m.shells.len(),m.street_trees.len(),m.lamps.len(),m.lights.len(),m.indices.len(),used);
    assert_eq!(m.shells.len(),4852);
    assert!(used>0);
    for (name,offset) in [("near",[80.,-72.]),("far",[320.,384.])]{
        let distance=m.shells.iter().map(|p|(p.center.x-s[0]-offset[0]).hypot(p.center.z-s[2]-offset[1])-s[3].hypot(s[5])-p.extent.x.hypot(p.extent.z)-8.).min_by(f32::total_cmp).unwrap();
        eprintln!("FIRST {name} margin {distance}");
    }
    shells.flush().unwrap();triangles.flush().unwrap();attachments.flush().unwrap();
}
