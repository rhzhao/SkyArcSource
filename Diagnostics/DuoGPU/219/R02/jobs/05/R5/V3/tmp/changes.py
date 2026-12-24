from pathlib import Path
def edit(name,pairs):
    path=Path(name)
    text=path.read_text()
    for old,new in pairs:
        assert text.count(old)==1,(name,old)
        text=text.replace(old,new)
    path.write_text(text)
p=Path('patch.py')
s=p.read_text()
s=s[:s.index('def _target')] + s[s.index('def prepare'):s.index('def _install')] + s[s.index('OBSERVE ='):s.index('def apply_vb')]
p.write_text(s.replace('Import and apply after G1, on a D/work clone.', 'Offline source-only transform. No installation entry.').replace('import os\n','').replace('import tempfile\n',''))
edit('patch.py',[
('    render=one(render,foreground,ABORT+foreground)', '''    render=one(render,foreground,ABORT+foreground)
    fail='                eprintln!("Metal render target allocation failed {input:?}");'
    render=one(render,fail,fail+"""
                if super::v3::launched() {
                    self.abort_v3("render target allocation failed");
                    if let Some(t)=trial.as_mut(){t.interrupt();}
                }""")'''),
('                if scene.v3_active {\n                    scene.v3_close','                if super::v3::launched() {\n                    scene.v3_close'),
("    if 'Mode::Split => draw(ix)'",'''    if 'EDGE_ENABLED: bool = false' not in v1:
        raise ValueError("V remains sealed")
    if 'Mode::Split => draw(ix)' '''),
("('v3.rs','v3_core.rs','v3_close.rs')","('v3.rs','v3_core.rs','v3_close.rs','tail_io.rs')"),
("    if vb:\n        if 'EDGE",'''    if "fn verify_final219(" in v1:
        additions["v3.rs"]=one(additions["v3.rs"],"/* V1 final */",
            'super::geometry::v219::verify_final219(&self.dir,"nora-stages","VO")?;')
    if vb:
        if 'EDGE'''),
('indirect:Option<(&metal::BufferRef,u64)>','indirect:Option<(&metal::BufferRef,usize,u64)>'),
('if let Some((args,at))','if let Some((args,slot,at))'),
('let _=(args,at);','let _=(args,slot,at);'),
('''if at%20!=0 || at.checked_add(20).is_none_or(|end|end>args.length()) {
                return Err("invalid argument offset")
            }''','''if args.contents().is_null() || args.length()%20!=0
                || (slot as u64).checked_mul(20)!=Some(at)
                || at.checked_add(20).is_none_or(|end|end>args.length()) {
                return Err("invalid static argument binding")
            }
            // SAFETY: private immutable CPU-written full/control buffer only.
            // The GPU-written proposal buffer never enters this interface.
            let words=unsafe{args.contents().cast::<[u32;5]>().add(slot).read_unaligned()};
            if words != [ix.end-ix.start,1,ix.start,0,0] {
                return Err("static argument differs from expected index range")
            }'''),
("args:&metal::BufferRef,at:u64)')","args:&metal::BufferRef,slot:usize,at:u64)')"),
('buf,ix,Some((args,at)))','buf,ix,Some((args,slot,at)))'),
("        ('// VB module',", '''        ('/* VB complete */','|| self.vb.as_ref().is_some_and(|state| !state.complete())'),
        ('// VB module',''')])
edit('v3_vb.rs',[
('    indirect: Vec<Buffer>,','    indirect: Vec<Buffer>,\n    issued: Vec<(usize,u64)>,'),
('d_head,d_tail,i_head,i_tail"', 'd_head,d_tail,i_head,i_tail,bound_slot,byte_offset,full_count,full_instances,full_first,full_base,full_instance,proposal_executed"'),
('        let indirect = count_samples(','''        let mut issued=Vec::with_capacity(n);
        let indirect = count_samples('''),
('''                city[s.page].v3_indirect(e, s.first..s.first + s.count, &full, i as u64 * STRIDE)''','''                let offset=(i as u64).checked_mul(STRIDE).ok_or("argument overflow")?;
                if i!=issued.len() {return Err("wrong static argument ordinal");}
                city[s.page].v3_indirect(e, s.first..s.first + s.count, &full, i, offset)?;
                issued.push((i,offset));
                Ok(())'''),
('            indirect,\n','            indirect,\n            issued,\n'),
('            || f.indirect.len() != groups(n)','            || f.indirect.len() != groups(n)\n            || f.issued.len()!=n'),
('''                writeln!(self.log,"{generation}''','''                let (bound,offset)=f.issued[i];
                if bound!=i || offset!=i as u64*STRIDE {return Err("static command drift".into());}
                let [fc,fi,ff,fb,finst]=keep;
                writeln!(self.log,"{generation}'''),
('{base_instance},{},{},{},{},{},{}"', '{base_instance},{},{},{},{},{},{},{bound},{offset},{fc},{fi},{ff},{fb},{finst},0"'),
('    pub(super) fn flush(', '    pub(super) fn complete(&self)->bool {self.evidence.complete()}\n\n    pub(super) fn flush(')])
p=Path('v3_merge.rs')
s=p.read_text()
s=s[:s.index('    // One fixed port')] + '''    // Current camera selection only. Stratify across the full retained sequence,
    // before reading any counts. No previous frame or winner is an input.
    pub(super) fn append_port(&mut self, serial:u32, slots:&[Slot]) {
        if !super::audit::port(serial) {return;}
        let kept:Vec<_>=slots.iter().enumerate().filter(|(_,s)|s.plane==0).collect();
        let n=kept.len().min(16);
        for j in 0..n {
            let (i,s)=kept[(2*j+1)*kept.len()/(2*n)];
            self.draws.push(s.clone());
            self.source.push(i..i+1);
        }
    }
''' + s[s.index('    pub(super) fn positives'):]
p.write_text(s.replace('plan.append_port(249','plan.append_port(246').replace('15..16);','96..97);'))
p=Path('merge_probe.py')
s=p.read_text().split('def apply(')[0]
p.write_text(s.replace("merge_log: BufWriter<File>,","merge_log: BufWriter<File>, port_hit:bool,").replace("'merge_log,'","'merge_log,port_hit:false,'").replace("if serial==250 {","if audit::port(serial) {").replace('if serial==250 && !positive','self.port_hit |= audit::port(serial) && positive;\n        if serial==276 && !self.port_hit').replace("        ('// VB module',","        ('/* VB complete */','|| !self.port_hit'),\n        ('// VB module',"))
