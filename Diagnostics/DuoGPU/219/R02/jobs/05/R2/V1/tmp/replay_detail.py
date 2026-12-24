from pathlib import Path
p=Path('census.rs'); s=p.read_text()
s=s.replace('    old_runs: u32,','    old_runs: u32,\n    fallback_draws:u32,\n    odd_starts:u32,').replace('            old_runs: 0,','            old_runs: 0,\n            fallback_draws:0,\n            odd_starts:0,')
s=s.replace('        if let Some(old) = old.as_ref() {','''        let mut legacy:Vec<Range<u32>>=Vec::new();
        if let Some(old) = old.as_ref() {''')
s=s.replace('                s.old_runs += 1;', '''                if let Some(last)=legacy.last_mut().filter(|a|a.end==r.first) {
                    last.end=r.first+r.count;
                } else { legacy.push(r.first..r.first+r.count); }
                s.old_runs += 1;''')
s=s.replace('        s.v3.page(page, page as u64, if short { 2 } else { 4 }, entries)\n            .unwrap();','''        let original=s.v3.page(page, page as u64, if short { 2 } else { 4 }, entries)
            .unwrap();
        if old.is_some() {
            assert_eq!(legacy,original,"R1 range disagreement");
        } else {
            s.fallback_draws+=original.len() as u32;
        }
        if short {
            s.odd_starts+=original.iter().filter(|r|r.start%2!=0).count() as u32;
        }''')
s=s.replace('    assert_eq!(page, 22);','''    assert_eq!(page, 22);
    println!("R1 merged ranges match selected A, physical compact calls incl fallback={} odd A starts={}",
        samples.iter().map(|s|s.old_runs+s.fallback_draws).sum::<u32>(),
        samples.iter().map(|s|s.odd_starts).sum::<u32>());''')
p.write_text(s)
p=Path('forensic.py');s=p.read_text().replace("    os.environ[\"TMPDIR\"]=str(HERE/'tmp')","    (HERE/'tmp').mkdir(exist_ok=True)\n    os.environ[\"TMPDIR\"]=str(HERE/'tmp')")
s=s.replace('    print(\'frame totals\'',"""    print('frame totals'""")
s=s.replace('    print(\'port proposed triangles\'',"""    print('port proposed triangles'""")
s=s.replace("    print('cut219 SHA256'", """    assert all(int(r['a_samples'])==5 for r in real)
    print('cut219 SHA256'""")
s=s.replace('        marker=[r for r in cut', '        assert not drift\n        marker=[r for r in cut')
s=s.replace("            print('P'+period,'five A frame matches',name,agreements)", "            print('P'+period,'five A frame matches',name,agreements)\n            assert agreements==[690]*5")
p.write_text(s)
