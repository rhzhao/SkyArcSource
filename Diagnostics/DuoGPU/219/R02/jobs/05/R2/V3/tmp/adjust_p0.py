from pathlib import Path
p=Path("v3_core.rs")
s=p.read_text().replace("    pub width: u32,","    pub width: u32,\n    pub main_width: u32,")
s=s.replace('            || !matches!(p.width, 2 | 4)','''            // atlas150/02 page 1 is short in A. VO uses a separate aligned
            // u32 witness copy for its odd starts. Never widen the main draw.
            || p.main_width != if i==2 {2} else {4}
            || p.width!=4''')
s=s.replace('    let mut parents = expected.iter();','''    let mut parents = expected.iter();
    let mut last = None;
    let (mut kept,mut suffix)=(false,false);''')
s=s.replace('        let Some(p) = s.page.checked_sub', '''        // Exactly one kept interval (possibly empty) per A draw. A
        // contiguous pair of selected parents is still a single draw.
        if last!=Some((s.page,s.first)) {kept=false;suffix=false;}
        if s.plane==0 {
            if suffix {return Err("interior hole in A draw".into());}
            kept=true;
        } else if kept {suffix=true;}
        last=Some((s.page,s.first+s.count));
        let Some(p) = s.page.checked_sub''')
s=s.replace('pub fn controls(','''// Lead frames occupy [1,60]. 6.18 <= (serial-61)/30 < 7.18.
pub fn port(serial:u32)->bool { (247..=276).contains(&serial) }

#[derive(Default)]
pub struct Evidence { visible:bool, port_candidate:bool }
impl Evidence {
    pub fn note(&mut self,serial:u32,proposal:bool,samples:u64){
        self.visible|=samples>0;
        self.port_candidate|=port(serial)&&proposal;
    }
    pub fn complete(&self)->bool {self.visible && self.port_candidate}
}

pub fn controls(''')
s=s.replace('                width: 4,','                width: 4,main_width:if i==2 {2}else{4},')
s=s.replace('''        let r = rows();
        let one = [(1, 2, 0..9)];''','''        let mut r = rows();
        let one = [(1, 2, 0..9)];
        assert!(coverage(&pages,&one,&r).is_err());
        r[0].plane=1;
        r[1].plane=0;
        pages[2].main_width=4;
        assert!(coverage(&pages,&one,&r).is_err());
        pages[2].main_width=2;
        r[2].plane=2;
        let mut adjacent=r.clone();
        adjacent.push(Slot{tile:3,parent:9..12,first:9,plane:0,..r[2].clone()});
        assert!(coverage(&pages,&[(1,2,0..9),(1,3,9..12)],&adjacent).is_err());
        adjacent[3].first=12;
        adjacent[3].parent=12..15;
        assert!(coverage(&pages,&[(1,2,0..9),(1,3,12..15)],&adjacent).is_ok());''')
s=s.replace('    #[test]\n    fn order_gaps','''    #[test]
    fn no_vacuous_seal() {
        assert_eq!((1..=FRAMES).filter(|&i|port(i)).count(),30);
        let mut e=Evidence::default();
        e.note(246,true,0);e.note(277,true,0);e.note(247,false,20);
        assert!(!e.complete());
        e.note(276,true,0);
        assert!(e.complete());
        let mut no_visible=Evidence::default();
        no_visible.note(247,true,0);
        assert!(!no_visible.complete());
    }
    #[test]
    fn order_gaps''')
p.write_text(s)
p=Path('v3.rs')
s=p.read_text().replace('city[s.page].draw(e,','city[s.page].witness_draw219(e,').replace('    selected: Vec<usize>,','    selected: Vec<usize>,\n    draws:Vec<usize>,')
s=s.replace('    uploads: Vec<Page>,','    evidence:audit::Evidence,\n    uploads: Vec<Page>,').replace('                uploads: Vec::new(),','                evidence:Default::default(),\n                uploads: Vec::new(),')
s=s.replace('            width: m.index_bytes219(),','            width: m.index_bytes219(),main_width:m.main_index_bytes219(),')
s=s.replace('indices,width,selected','indices,width,main_width,selected,draws').replace('''        for (page, _, _) in parents {
            selected[*page - 1] += 1;
        }''','''        let mut draws=vec![0usize;pages.len()];
        let mut last=None;
        for (page, _, range) in parents {
            selected[*page - 1] += 1;
            if last!=Some((*page,range.start)){draws[*page-1]+=1;}
            last=Some((*page,range.end));
        }''')
s=s.replace('            selected,\n            slots,','            selected, draws,\n            slots,')
s=s.replace('"{serial},{},{},{},{},{},{}",','"{serial},{},{},{},{},{},{},{},{}",').replace('                p.selected[i]','                page.main_width,p.selected[i],p.draws[i]')
s=s.replace('                audit::reject_hit(s, *n)','                self.evidence.note(serial,s.plane!=0,*n);\n                audit::reject_hit(s, *n)')
s=s.replace('            let mut file = File::create_new(self.dir.join("v3.seal"))','            if !self.evidence.complete(){return Err("no V-A port candidate or visible geometry".into());}\n            let mut file = File::create_new(self.dir.join("v3.seal"))')
p.write_text(s)
p=Path('v3_vb.rs')
s=p.read_text().replace('city[s.page].draw(e,','city[s.page].witness_draw219(e,').replace('    observer: Observer,','    evidence:audit::Evidence,\n    observer: Observer,').replace('            observer,','            evidence: Default::default(),\n            observer,')
s=s.replace('                indirect::verify(', '                self.evidence.note(serial,hide!=0,da[j]);\n                indirect::verify(').replace('        self.log.flush().map_err(io)','        if serial==audit::FRAMES && !self.evidence.complete(){return Err("no V-B port candidate or visible geometry".into());}\n        self.log.flush().map_err(io)')
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace('''        e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle,self.index_type,
            &self.i,0,args,offset);''','''        let (ty,buf)=self.witness_indices219();
        e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle,ty,
            buf,0,args,offset);''')
s=s.replace("                'if mode != CityMode::Observe','subset(m, e, &m.scenery, selected);'):", "                'pub(super) experiment218: super::lab218::Stats,'):")
s=s.replace("    trial = read(\"trial.rs\")",'''    for attr in ('witness_draw219','witness_indices219','main_index_bytes219','generation219','index_bytes219'):
        if ('fn '+attr+'(') not in geometry:
            raise ValueError('V3 requires the P0 V1 API: '+attr)
    if 'Mode::Split => draw(ix)' in read('v219.rs'):
        raise ValueError('V3 rejects physical split control')
    trial = read("trial.rs")''')
p.write_text(s)
