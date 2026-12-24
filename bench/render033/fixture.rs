// Phone input order, including the 218 mobile relief budget. Test-only.
#[cfg(all(test, target_os="macos"))]
#[test]
#[ignore]
fn export_solar_city_223() {
    use crate::world::{self,lighting::Bake};
    use std::io::Write;
    assert!(["ATLAS_REFERENCE","ATLAS_DISTRICTS","SKYARC_FINE_CASTERS"].iter().all(|n|std::env::var_os(n).is_none()));
    let mut t=TraceBuilder {gp219_pages:Vec::new(), classes:Default::default(), terrain:Vec::new(),indices:Vec::new(),open:5,cap:MOBILE_CAP};
    let mut city=world::map_settlements(true,Bake::Survey,Some(127));
    let mut pages=0;
    world::kovik::districts(&mut city,|m| {t.add(&m,false);pages+=1;});
    t.add(&city,false);drop(city);
    let (ground,_)=world::terrain_for(Bake::Survey);
    t.add(&ground,true);drop(ground);
    t.fit(t.cap);
    let levels=t.classes.each_ref().map(Store::len);
    eprintln!("host reconstructed pages={pages} levels={levels:?} relief={} total={}",t.terrain.len()/3,t.buildings());
    assert_eq!(&levels[..5], &[3486334,142482,91342,0,0]);
    assert_eq!(t.terrain.len()/3,1318380);
    let mut out=std::fs::File::create_new(std::env::var_os("S07_POINTS").unwrap()).unwrap();
    for c in &t.classes { out.write_all(bytemuck::cast_slice(&c.points)).unwrap(); }
    out.sync_all().unwrap();
}
