from pathlib import Path
p=Path('fixture.rs')
s=p.read_text().replace('Single frozen harbour packet','Frozen 01 and 08 packets')
s=s.replace('mod world {', '''extern crate self as sky_world;
#[path = "__KOVIK__"]
pub mod kovik;
mod world {
    #[derive(Clone,Copy)]
    pub struct Center;
    impl Center { pub fn to_array(self)->[f32;3] { [0.;3] } }''')
s=s.replace('pub struct Tile {','''pub struct Tile {
        pub id: usize, pub center: Center, pub radius: f32, pub reach: f32,''')
s=s.replace('pub hiz_solid219: Vec<bool>,','''pub hiz_solid219: super::hiz219::Targets219,
        len:u32, generation:u64,''').replace('pub fn mask(m: &Mesh, facade: bool) -> Self {','''fn generation219(&self)->u64 {self.generation}
        fn index_bytes219(&self)->u32 {4}
        fn cuts219(&self)->Option<()> { Some(()) }
        pub fn mask(m: &Mesh, facade: bool, generation219:u64) -> Self {''')
s=s.replace('                facade,','''                facade, generation:generation219, len:m.indices.len() as u32,''')
s=s.replace('    let data = std::fs::read("08.bin").unwrap();','''    let file = std::env::args().nth(1).unwrap();
    let data = std::fs::read(&file).unwrap();''').replace('            far: first..','''            id: tiles.len(), center:world::Center,radius:1.,reach:1.,
            far: first..''')
s=s.replace('    let v1 = v219::Page::build(&m.vertices, &m.indices, &tiles).unwrap();','''    let water = |x:f32,z:f32| kovik::stage(x.into(),z.into()).unwrap_or(0.).max(0.) as f32 + 1.;
    let v1 = v219::Page::build(&m.vertices, &m.indices, &tiles, 7, false, water).unwrap();
    assert!(v1.matches(&tiles,ni,7,4,[u64::from(nv)*24,u64::from(ni)*4]));
    assert!(!v1.matches(&tiles,ni,8,4,[u64::from(nv)*24,u64::from(ni)*4]));
    let (mut old_count, mut old_tris) = (0, 0);''')
s=s.replace('let page = geometry::Page::mask(&m, true);','''let mut page = geometry::Page::mask(&m, true, 7);
    assert!(page.hiz_ready219());''')
s=s.replace('            let expected = ids','''            let old = ids''')
s=s.replace('            assert_eq!(q.opaque_static, expected);','''            if old {old_count+=1;old_tris+=r.count/3;}
            let expected=ids.iter().all(|&i|{
                let v=&m.vertices[i as usize];
                let [x,y,z]=v.p;
                !matches!(v.paint[3] as u8,24..=28|31|46|48|50..=52|65..=255)
                    && y > water(x,z)
            });
            assert_eq!(q.generation, 7);
            assert_eq!(q.opaque_static, expected);''')
s=s.replace('    println!("218 atlas154/08: {n} faces, {} parent tiles, {count} V1 slots, {trusted} material-eligible ({tris} triangles), all slots checked",tiles.len());','''    println!("218 {file}: {n} faces, {} parent tiles, {count} R2 slots, old materials on R2 {old_count} slots ({old_tris} triangles), new {trusted} slots ({tris}/{} triangles), bitmap {} B",tiles.len(),ni/3,(ni/3).div_ceil(64)*8);''')
s=s.replace('Replace one material with glass', 'Replace one material with water').replace('m.vertices[idx].paint[3] = 32.;','''page.generation=8;
    assert!(!page.hiz_ready219());
    assert_eq!(page.hiz_query219(r.first,r.count,r.bounds).generation,0);
    m.vertices[idx].paint[3] = 31.;''')
s=s.replace('geometry::Page::mask(&m, true);','geometry::Page::mask(&m, true, 8);').replace('geometry::Page::mask(&m, true)','geometry::Page::mask(&m, true, 9)').replace('-> 32 ->','-> 31 ->')
p.write_text(s)
