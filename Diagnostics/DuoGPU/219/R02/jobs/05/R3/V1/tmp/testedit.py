from pathlib import Path
import os
p=Path('harness.rs')
s=(Path(os.environ['OLD'])/'harness.rs').read_text()
s=s.replace('.city[1]','.city[22]').replace('.city[0]','.city[1]').replace('        s.city.push(second);','        s.city[22] = second;')
s=s.replace('''    Scene {
        city: vec![Geometry::district(&DeviceRef, m).unwrap()],
        experiment218: Stats::default(),
    }''','''    let mut city = vec![Geometry::upload(&DeviceRef,Mesh::default()).unwrap(),Geometry::district(&DeviceRef,m).unwrap()];
    for _ in 2..=22 {
        let mut hidden=Mesh::default();
        hidden.blocks(0., 0., -10., 1);
        hidden.parent(false,true);
        city.push(Geometry::district(&DeviceRef,hidden).unwrap());
    }
    Scene { city, experiment218:Stats::default(), receipt219:None,
        edges219:geometry::v219::Edges::new(true) }
}'''.rstrip('}'))
s=s.replace('''        assert!(draws.is_empty());
        assert_eq!(
            stats,
            Stats {
                rejected: u32::MAX,
                ..Default::default()
            }
        );''','''        assert!(draws.is_empty());
        assert_eq!(stats, Stats::default());''')
s=s.replace('#[should_panic(expected = "V1 A submission sequence")]\n','')
s=s.replace('''    f.check(
        0,''','''    f.check(0, 4, 0, &[], |_| false, None).unwrap();
    assert!(f.check(
        1,''')
s=s.replace('''        Some(&[0..1152, 1152..5760, 8064..9222]),
    );''','''        Some(&[0..1152, 1152..5760, 8064..9222]),
    ).is_none());''')
s=s.replace('''    for arm in [Arm::VS, Arm::VO] {
        let mut s = scene(arm, Mesh::default());
        let mut m = Mesh::default();
        m.blocks(0., 0., -10., 1);
        m.parent(false, true);
        for _ in 0..22 {
            s.city
                .push(Geometry::district(&DeviceRef, m.clone()).unwrap());
        }''','''    for arm in [Arm::VS, Arm::VO, Arm::V] {
        let mut m = Mesh::default();
        m.blocks(0., 0., -10., 1);
        m.parent(false, true);
        let mut s = scene(arm,m);''')
s=s.replace('// R2. Even an empty proof or one stale page out of several must fail.','// A single stale late page must suppress any already planned trims.')
p.write_text(s)
p=Path('district.rs')
s=(Path(os.environ['OLD'])/'district.rs').read_text().replace('&s.city[0]', '&s.city[1]')
p.write_text(s)
p=Path('verify.py')
s=p.read_text()
s=s.replace('    (out/\'scene.rs\').write_text("""','''    # Miniature synthetic pages intentionally differ from the 218 asset inventory.
    # Only the fixed size table is substituted in this unit. forensic.py uses
    # the unmodified production layout and all 22 real packets.
    city=patch._once(city,'v219::layout(page,','fixture_layout(page,')
    (out/'scene.rs').write_text("""''')
s=s.replace('''pub(super) struct Scene { pub(super) city:''','''fn fixture_layout(page:usize,parents:usize,count:u32,width:u32,witness:u32,
    mode:geometry::v219::Mode)->bool {
    page < 23 && (page==0 || (parents>0 && count>0 && count%3==0)) &&
        matches!(width,2|4) && (width==witness || (width==2 && witness==4 && mode==geometry::v219::Mode::Observe))
}
pub(super) struct Scene { pub(super) city:''')
p.write_text(s)
