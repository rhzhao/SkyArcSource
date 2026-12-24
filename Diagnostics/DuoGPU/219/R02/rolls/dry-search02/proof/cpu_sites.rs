// Test-only host replay. The map builder matches the phone's Studio exclusions.
#[cfg(test)]
#[test]
fn dry_sites_all_packets_offline() {
    use dyn219::Mode;
    use std::hash::Hasher;
    assert!(std::env::var_os("ATLAS_DISTRICTS").is_none());
    assert!(std::env::var_os("ATLAS_REFERENCE").is_none());
    let mut keys = Vec::new();
    for mode in [Mode::Base, Mode::Remove, Mode::Move, Mode::Undo, Mode::Redo, Mode::Rebuild, Mode::Paint, Mode::Reject] {
        assert!(!dyn219::active());
        dyn219::arm(mode);
        let mut m=map_settlements(true,lighting::Bake::Survey,Some(127));
        let existing:Vec<[f32;12]>=m.shells.iter().map(|s|[s.center.x,s.center.y,s.center.z,s.extent.x,s.extent.y,s.extent.z,s.axis.x,s.axis.y,0.,0.,0.,0.]).collect();
        let site=dyn219::Terrain{ground:sky_world::relief::surface,water:sky_world::water};
        for off in [dyn219::NEAR,dyn219::FAR]{
            let delta=dyn219::destination(site,off,&existing).unwrap();
            if mode==Mode::Base { eprintln!("DEST {delta:?} actual pre-district shells {}",existing.len()); }
        }
        let mut md=std::collections::hash_map::DefaultHasher::new();
        let mut tri=0usize;
        let mut pages=0;
        let mut vertices=0;
        kovik::districts(&mut m, |p| {
            assert_eq!(p.indices.len()%3,0);
            tri+=p.indices.len()/3;
            vertices+=p.vertices.len();
            pages+=1;
            md.write_usize(p.vertices.len());
            md.write(bytemuck::cast_slice(&p.vertices));
            md.write_usize(p.indices.len());
            md.write(bytemuck::cast_slice(&p.indices));
            md.write_usize(p.casters.start as usize);
            md.write_usize(p.casters.end as usize);
        });
        let mut d=dyn219::disarm().unwrap();
        let r=d.finish();
        for l in &r.lines{println!("{}",l);}
        assert!(r.ok, "{mode:?}");
        assert_eq!(d.views(),dyn219::frozen_views());
        let mesh=md.finish();
        let mut grid=std::collections::hash_map::DefaultHasher::new();
        let reflections=m.reflection_grid();
        grid.write(bytemuck::cast_slice(&reflections));
        let k=(pages,tri,vertices,mesh,m.shells.len(),grid.finish());
        eprintln!("COLD {mode:?} pages={} triangles={} vertices={} arrays={:016x} shells={} grid={:016x}",k.0,k.1,k.2,k.3,k.4,k.5);
        assert_eq!(tri,8366240-if mode==Mode::Remove {3245}else{0});
        assert_eq!(vertices,16908462-if mode==Mode::Remove {6497}else{0});
        match mode{
            Mode::Base=>(),
            Mode::Undo|Mode::Reject=>assert_eq!(k,keys[0]),
            Mode::Redo=>assert_eq!(k,keys[2]),
            Mode::Paint=>{assert_ne!(k.3,keys[0].3);assert_eq!(k.5,keys[0].5);},
            _=>{assert_ne!(k.3,keys[0].3);assert_ne!(k.5,keys[0].5);},
        }
        keys.push(k);
    }
    assert_eq!(keys.len(),8);
}
