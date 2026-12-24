exec(open('tmp/edit.py').read().split('change("patch.py"')[0])
change('v3_merge.rs',('    source: Vec<Range<usize>>,','    source: Vec<Range<usize>>,\n    pub(super) proposals: usize,'),('''                    && last.tile == s.tile
                    && last.parent == s.parent''','''                    && ((slots[i-1].tile == s.tile && slots[i-1].parent == s.parent)
                        || (slots[i-1].tile < s.tile && slots[i-1].parent.end == s.parent.start))'''),('                    last.count = end - last.first;', '                    last.count = end - last.first;\n                    last.parent.end=s.parent.end;'),('        Ok(result)','''        result.proposals=result.draws.len();
        Ok(result)'''),('    pub(super) fn record(','''    // One fixed port frame, selected before observing hits. Repeat all kept
    // segments there so no visibility guess or cross-frame evidence is needed.
    pub(super) fn append_port(&mut self,serial:u32,slots:&[Slot]){
        if serial==250 {
            for (i,s) in slots.iter().enumerate().filter(|(_,s)|s.plane==0){
                self.draws.push(s.clone());
                self.source.push(i..i+1);
            }
        }
    }
    pub(super) fn positives(&self,start:usize,hits:&[u64],original:&[u64])->Result<bool,String>{
        let mut positive=false;
        for (j,&n) in hits.iter().enumerate(){
            let i=start+j;
            if i>=self.proposals {
                let index=self.source.get(i).ok_or("missing control mapping")?.start;
                if original.get(index)!=Some(&n) {return Err("VM/VA control disagreement".into())}
                positive|=n>0;
            }
        }
        Ok(positive)
    }

    pub(super) fn record('''),('let tail = words[len + 1];','let tail = words[len + 2];'),('            if hits != 0 {','            if i<self.proposals && hits != 0 {'),('&[1, 0, 0, 0, 0, 0, 2]', '&[1, 0, 0, 0, 0, 0, 1, 2]'),('&[1, 0, 0, 1, 0, 0, 2]', '&[1, 0, 0, 1, 0, 0, 1, 2]'),('&[1, 0, 2]', '&[1, 0, 1, 2]'),('    fn never_promote_short_or_stale_or_overflow()', '''    fn consecutive_parents_and_real_control(){
        let mut slots=[slot(0,1),slot(3,2),slot(6,3),slot(9,0)];
        slots[0].parent=0..3;
        for s in &mut slots[1..]{s.tile=1;s.parent=3..12;}
        let mut plan=Plan::new(&slots,&[PAGE]).unwrap();
        assert_eq!(plan.source,[0..3]);
        assert_eq!(plan.draws[0].count,9);
        plan.append_port(250,&slots);
        assert!(plan.positives(0,&[0,5],&[0,0,0,5]).unwrap());
        assert!(plan.positives(0,&[0,0],&[0,0,0,5]).is_err());
        assert!(!plan.positives(0,&[0,0],&[0,0,0,0]).unwrap());
        assert!(plan.positives(0,&[0,0],&[]).is_err());
    }

    #[test]
    fn never_promote_short_or_stale_or_overflow()'''))
p=Path('v3_merge.rs')
p.write_text(p.read_text().replace('&[1, 2], &mut Vec::new()', '&[1, 1, 2], &mut Vec::new()'))
change('merge_probe.py',('let merged=merge::Plan::new(&slots,&pages)?;', 'let mut merged=merge::Plan::new(&slots,&pages)?;\n        merged.append_port(self.serial+1,&slots);'),('&bind,&depth,false,','&bind,&depth,false,u,false,'),('        for (g,b) in p.merge_buffers.iter().enumerate(){','''        let mut original=Vec::new();
        if serial==250 {
            for (g,b) in p.batches.iter().enumerate(){
                let n=(p.slots.len()-g*GROUP).min(GROUP);
                original.extend_from_slice(audit::controls(&readback(b,n+3)?,n)?);
            }
        }
        let mut positive=false;
        for (g,b) in p.merge_buffers.iter().enumerate(){'''),('let words=readback(b,n+2)?;','''let words=readback(b,n+3)?;
            record_controls(&mut self.controls,serial,"VM",g,n,&words)?;
            positive|=p.merged.positives(g*GROUP,audit::controls(&words,n)?,&original)?;'''),('        self.merge_log.flush().map_err(io)?;', '''        if serial==250 && !positive {return Err("missing VM visible port geometry".into())}
        self.merge_log.flush().map_err(io)?;'''))
