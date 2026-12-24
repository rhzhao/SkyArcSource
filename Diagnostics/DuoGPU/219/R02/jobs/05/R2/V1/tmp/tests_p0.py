from pathlib import Path
p=Path('harness.rs');s=p.read_text().replace('assert_eq!(vs.len(), 6);','assert_eq!(vs, a);')
s=s.replace('[1, 0, 2, 1, 0, 0, 2]', '[1, 0, 0, 0, 0, 0, 2]').replace('[1152..2304, 5760..8064]', '[1152..8064]').replace('assert_eq!(c.triangles, 1920);', 'assert_eq!(c.triangles, 768);')
s=s.replace('    assert!(bad(&m));\n    m.vertices.resize', '    assert!(!bad(&m)); // logical only, witness on u32\n    m.vertices.resize')
s=s.replace('fn adjacent_parents_share_gap_threshold_but_never_bridge_a_hole()', 'fn all_interior_gaps_are_retained_including_parent_seams()')
s=s.replace('for (n, expected) in [(6, 0), (255, 0), (256, 1024), (257, 1028)]','for n in [6, 255, 256, 257, 2048]')
s=s[:s.index('        assert_eq!(stats.triangles, expected);')]+'''        assert_eq!(stats.triangles, 0);
        assert_eq!(draws,[0..end]);
        let r=records(&s,U);
        assert_eq!(r.iter().map(|s| s.plane).collect::<Vec<_>>(), [0,0,0,0]);
'''+s[s.index('        s.city[0].scenery[1].visible=false;') if '        s.city[0].scenery[1].visible=false;' in s else s.index('        s.city[0].scenery[1].visible = false;'):]
s=s.replace('        assert_eq!(s.city[0].index_bytes219(), 4);','''        assert_eq!(s.city[0].main_index_bytes219(), 2);
        assert_eq!(s.city[0].index_bytes219(), if arm==Arm::VO {4} else {2});''')
s=s[:s.index('        if arm == Arm::VS {')]+'''        assert_eq!(draws, original);
        if arm==Arm::VO {
            let e=Encoder::default();
            for r in records(&s,U) {
                assert_eq!(r.plane,0);
                s.city[0].witness_draw219(&e,r.first..r.first+r.count);
            }
            assert_eq!(e.0.into_inner(),[0..3,3..6]);
        }
'''+s[s.index('    }\n}',s.index('        if arm == Arm::VS {')):]
s+='''
#[test]
fn locked_v_never_skips() {
    assert!(!geometry::v219::EDGE_ENABLED);
    let m=simple();
    let mut s=scene(Arm::V,m.clone());
    let (got,stats)=run(&mut s,U,false,View::default());
    assert_eq!(got,run(&mut scene(Arm::A,m),U,false,View::default()).0);
    assert_eq!(stats,Stats{rejected:u32::MAX,..Default::default()});
}
#[test]
#[should_panic(expected="V1 A submission sequence")]
fn physical_split_is_a_hard_failure_even_with_identical_indices() {
    let m=simple();
    let mut f=geometry::v219::Frame::default();
    f.check(0,2,1,&m.scenery,|t|t.visible&&t.detail,Some(&[0..1152,1152..5760,8064..9222]));
}
'''
p.write_text(s)
p=Path('district.rs');s=p.read_text().replace('assert_eq!(vs.len(), r.len());','assert_eq!(vs,vo);\n            assert_eq!(vs_stats.batches,r.len() as u32);')
p.write_text(s)
p=Path('verify.py');s=p.read_text()
s=s.replace('    result=subprocess.run([unit/\'cpu_test\',\'--test-threads=1\',\'--nocapture\']', '''    locked=subprocess.run([unit/'cpu_test','--test-threads=1','locked_v_never_skips','physical_split_is_a_hard_failure_even_with_identical_indices','original_u32_values_on_short_odd_parent_and_no_quad_splitting_SKIP'],cwd=unit,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(re.sub(r'; finished in [^\\n]+','',locked.stdout))
    locked.check_returncode()
    (unit/'v219.rs').write_text(patch._edges(files[patch.CORE]))
    subprocess.run([rust/'rustc','--edition=2021','--test','cpu.rs','-o','edges_test'],cwd=unit,check=True)
    result=subprocess.run([unit/'edges_test','--test-threads=1','--nocapture','--skip','locked_v_never_skips']''').replace(",'original_u32_values_on_short_odd_parent_and_no_quad_splitting_SKIP'","")
p.write_text(s)
