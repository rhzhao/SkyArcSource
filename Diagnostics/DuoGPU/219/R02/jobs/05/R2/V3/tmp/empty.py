from pathlib import Path
p=Path('v3_core.rs')
s=p.read_text().replace('if !planned.is_empty() && seen == planned {','if seen == planned {')
s=s.replace('''    inventory(pages)?;
    let t = validate(slots)?;''','''    inventory(pages)?;
    // A fully checked view may legitimately select no compact parents.
    // Never let empty observation alone stand in for a successful visit.
    if expected.is_empty() && slots.is_empty() {return Ok(Totals::default());}
    let t = validate(slots)?;''')
s=s.replace('if s.tile >= p.tiles || s.parent.end > p.indices || (p.width == 2 && s.first % 2 != 0) {','if s.tile >= p.tiles || s.parent.end > p.indices || (p.width == 2 && s.first % 2 != 0) || (p.main_width==2 && s.plane!=0) {')
s=s.replace('        assert!(coverage(&pages, &[], &[]).is_err());','''        assert_eq!(coverage(&pages, &[], &[]).unwrap(),Totals::default());
        assert!(coverage(&pages,&one,&[]).is_err());
        assert!(coverage(&pages[1..],&[],&[]).is_err());
        assert!(actual(&[],None).is_err());
        assert!(actual(&[],Some(&[])).is_ok());''')
p.write_text(s)
p=Path('v3.rs')
s=p.read_text().replace('    n.div_ceil(GROUP)\n','    n.div_ceil(GROUP).max(1)\n').replace('    if slots.is_empty()\n        || depth.width()', '    if depth.width()')
p.write_text(s)
p=Path('v3_vb.rs')
s=p.read_text().replace('            return Err("empty V-B frame".into());','            return Ok(None); // Full-page/selection checks and both V-A controls still apply.')
s=s.replace('        let observation = replay(&self.observer, stamp, &queries)?;','''        if slots.iter().zip(&queries).any(|(s,q)|q.generation==0 ||
            q.generation!=city[s.page].generation219() ||
            q.bounds.map(f32::to_bits)!=s.bounds.map(f32::to_bits)){
            return Err("wrong V-B target upload or bounds".into());
        }
        let observation = replay(&self.observer, stamp, &queries)?;''')
s=s.replace('            return Err("missing V-B frame".into());','''            if !slots.is_empty() || clear.len()!=1 {return Err("missing V-B frame".into());}
            return self.close_frame(serial);''')
s=s.replace('        if serial == audit::FRAMES && !self.evidence.complete() {','''        self.close_frame(serial)
    }

    fn close_frame(&mut self,serial:u32)->Result<(),String>{
        if serial == audit::FRAMES && !self.evidence.complete() {''')
p.write_text(s)
p=Path('verify.py')
s=p.read_text().replace("and 0<n<=sum", "and 0<=n<=sum")
s=s.replace('    draw_total=0','    draw_total=0\n    empty=[]')
s=s.replace('        window = 6.18', '''        if n==0:
            require(not any(x[0] for x in counts) and tris==expected==cut==0, f'unexplained empty frame {serial}')
            empty.append(serial)
        window = 6.18''')
s=s.replace('                    and 0<=plane<=4','                    and 0<=plane<=4 and (page!=3 or plane==0)')
s=s.replace('        require(old and old[3]==old[4]', '        require((not old or old[3]==old[4])')
s=s.replace('return dict(frames=COUNT,slots=total,','return dict(frames=COUNT,slots=total,independent_empty_frames=empty,')
p.write_text(s)
p=Path('test_proof.py')
s=p.read_text()
a=s.index('    def test_empty_frame')
b=s.index('    def test_split_batch',a)
s=s[:a]+'''    def empty_tail(self,start):
        self.rows=self.rows[:3*(start-1)]
        self.vb=self.vb[:3*(start-1)]
        for i in range(start-1,COUNT):
            self.route[i].update(batches=0,candidates=0,tris=0,candidate_tris=0)
            self.groups[i][7]=0
            self.v1[i][6:10]=[0,0,0,0]
            self.pages[i*len(FROZEN)+1][-2:]=[0,0]

    def test_empty_tail_must_have_pages_selection_draw_ledger_and_controls(self):
        self.empty_tail(652)
        self.assertEqual(self.check()['independent_empty_frames'],list(range(652,691)))
        last=(COUNT-1)*len(FROZEN)+1
        self.pages[last][-2:]=[1,1]
        with self.assertRaisesRegex(ValueError,'unexplained empty'): self.check()
        self.pages[last][-2:]=[0,0]
        self.groups[-1][-1]=0
        with self.assertRaises(ValueError): self.check()
        self.groups[-1][-1]=2
        self.pages.pop()
        with self.assertRaises(ValueError): self.check()

    def test_all_empty_is_not_proof(self):
        self.empty_tail(1)
        with self.assertRaisesRegex(ValueError,'insufficient V-A'): self.check(False)

'''+s[b:]
p.write_text(s)
p=Path('test_receipt.py')
s=p.read_text().replace('    src.setUp()','    src.setUp()\n    src.empty_tail(652)')
p.write_text(s)
