from pathlib import Path
p=Path('v3_core.rs')
s=p.read_text().replace('pub fn inventory(','''// Independent reconstruction of the 218 subset calls, including the base
// survey page. Compare with V1's release assertions and frame sidecar offline.
#[derive(Default,Debug,PartialEq,Eq)]
pub struct Summary {
    pub pages:usize, pub parents:usize, pub draws:usize,
    pub uploads:u64,pub parent_hash:u64,pub a_hash:u64,
}
fn append(h:&mut u64,fields:&[u64]){
    for x in fields {*h=(*h ^ *x).wrapping_mul(0x100000001b3);}
}
impl Summary {
    pub fn page(&mut self,page:usize,generation:u64,width:u32,
                entries: impl Iterator<Item=(usize,Range<u32>,u32)>)->Result<(),String>{
        if self.pages!=page || !matches!(width,2|4) || (generation==0)!=(page==0) {
            return Err("wrong A page sequence".into());
        }
        self.pages+=1;
        append(&mut self.uploads,&[page as u64,generation,width.into()]);
        let mut runs:Vec<Range<u32>>=Vec::new();
        let mut last=None;
        for (tile,ix,reach) in entries {
            if ix.is_empty() || ix.start%3!=0 || ix.end%3!=0 || last.is_some_and(|i|i>=tile) {
                return Err("invalid A parent".into());
            }
            last=Some(tile);
            self.parents+=1;
            append(&mut self.parent_hash,&[page as u64,tile as u64,ix.start.into(),ix.end.into(),reach.into()]);
            match runs.last_mut(){
                Some(r) if r.end>ix.start=>return Err("overlapping A parents".into()),
                Some(r) if r.end==ix.start=>r.end=ix.end,
                _=>runs.push(ix),
            }
        }
        self.draws+=runs.len();
        append(&mut self.a_hash,&[page as u64,width.into(),runs.len() as u64]);
        for r in runs {append(&mut self.a_hash,&[r.start.into(),r.end.into()]);}
        Ok(())
    }
}

pub fn inventory(''')
s=s.replace('    #[test]\n    fn no_vacuous_seal', '''    #[test]
    fn parent_lod_and_draw_identity() {
        let make=|reach:u32,segments:&[(usize,Range<u32>)]|{
            let mut out=Summary::default();
            out.page(0,0,4,std::iter::empty()).unwrap();
            out.page(1,9,4,segments.iter().map(|(i,r)|(*i,r.clone(),reach))).unwrap();
            out
        };
        let a=make(5,&[(0,0..6),(1,6..12),(3,15..18)]);
        let b=make(5,&[(0,0..12),(3,15..18)]);
        let c=make(6,&[(0,0..6),(1,6..12),(3,15..18)]);
        assert_eq!((a.pages,a.parents,a.draws),(2,3,2));
        assert_ne!(a.parent_hash,b.parent_hash);
        assert_ne!(a.parent_hash,c.parent_hash);
        assert_eq!(a.a_hash,b.a_hash);
        assert_eq!(a.a_hash,c.a_hash);
        assert_ne!(a.a_hash,make(5,&[(0,0..6),(1,9..12),(3,15..18)]).a_hash);
    }
    #[test]
    fn no_vacuous_seal''')
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace('                    let mut parents=Vec::new();','                    let mut parents=Vec::new();\n                    let mut summary=super::v3::Summary::default();')
s=s.replace('''                        if page==0 && !m.facade {continue;}''','''                        summary.page(page,m.generation219(),m.main_index_bytes219(),
                            m.scenery.iter().enumerate().filter_map(|(i,tile)| {
                                if !visible(&clip,tile) || !range(tile,1.) {return None;}
                                if page!=0 {parents.push((page,i,tile.far.clone()));}
                                Some((i,tile.far.clone(),tile.reach.to_bits()))
                            }))?;
                        if page==0 && !m.facade {continue;}''')
s=s.replace('''                        for (i,tile) in m.scenery.iter().enumerate() {
                            if visible(&clip,tile) && range(tile,1.) {
                                parents.push((page,i,tile.far.clone()));
                            }
                        }
''','')
s=s.replace('v.period, slots, &parents','v.period, slots, summary, &parents')
p.write_text(s)
p=Path('v3.rs')
s=p.read_text().replace('pub(super) use audit::Slot;','pub(super) use audit::{Slot,Summary};')
s=s.replace('    visit_matched: bool,','    visit_matched: bool,\n    summary:Summary,')
s=s.replace('    pages: BufWriter<File>,','    frames: BufWriter<File>,\n    pages: BufWriter<File>,')
s=s.replace('            let mut pages = BufWriter::new','''            let mut frames=BufWriter::new(File::create_new(dir.join("v3.frames.csv")).map_err(io)?);
            writeln!(frames,"serial,pages,parents,draws,uploads,parent_hash,a_hash").map_err(io)?;
            let mut pages = BufWriter::new''')
s=s.replace('                uploads: Vec::new(),','                uploads: Vec::new(),\n                frames,')
s=s.replace('        slots: Vec<Slot>,','        slots: Vec<Slot>,\n        summary:Summary,')
s=s.replace('            visit_matched: false,','            visit_matched: false,summary,')
s=s.replace('        for (i, page) in p.pages.iter().enumerate() {','''        let a=&p.summary;
        if a.pages!=p.pages.len()+1 || a.parents<p.selected.iter().sum::<usize>() || a.draws<p.draws.iter().sum::<usize>(){
            return Err("incomplete A ledger".into());
        }
        writeln!(self.frames,"{serial},{},{},{},{:016x},{:016x},{:016x}",
                a.pages,a.parents,a.draws,a.uploads,a.parent_hash,a.a_hash).map_err(io)?;
        for (i, page) in p.pages.iter().enumerate() {''')
s=s.replace('        self.pages.flush().map_err(io)?;', '        self.frames.flush().map_err(io)?;\n        self.pages.flush().map_err(io)?;')
s=s.replace('        let _ = self.pages.flush();','        let _ = self.frames.flush();\n        let _ = self.pages.flush();')
p.write_text(s)
