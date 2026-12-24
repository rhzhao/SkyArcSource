from pathlib import Path
p=Path("v3.rs")
s=p.read_text().replace('Programs, COLOR, DEPTH','Programs, DEPTH').replace('use audit::{Totals, FRAMES, GROUP};','use audit::{Page,Totals, FRAMES, GROUP};\nuse std::sync::{OnceLock,atomic::{AtomicBool,Ordering}};')
s=s.replace('    visit_matched: bool,','    visit_matched: bool,\n    pages: Vec<Page>,\n    selected: Vec<usize>,').replace('    rows: BufWriter<File>,','    uploads: Vec<Page>,\n    pages: BufWriter<File>,\n    rows: BufWriter<File>,')
s=s[:s.index('pub(super) fn requested()')]+'''struct Run {
    label: String,
    dir: PathBuf,
    hiz: usize,
}
static RUN:OnceLock<Run> = OnceLock::new();
static CLOSED: AtomicBool=AtomicBool::new(false);
const HAS_VB:bool=false;

fn invalid(dir:&std::path::Path, why:&str) {
    eprintln!("V3 INVALID {why}");
    if let Err(e)=File::create_new(dir.join("v3.invalid")).and_then(|mut f| writeln!(f,"{why}")) {
        eprintln!("V3 invalidation: {e}");
    }
}

pub(super) fn init(args:&[String], trial:bool)->bool{
    let count=|flag:&str|args.iter().filter(|s|s.as_str()==flag).count();
    let value=|flag:&str|args.windows(2).find(|p|p[0]==flag).map(|p|p[1].as_str());
    let hiz=count("--v3-hiz");
    if count("--v3-proof")==0 && hiz==0 {return true;}
    let Some(label)=value("--run").filter(|s| count("--run")==1 && !s.is_empty() && s.len()<=48 &&
         s.bytes().all(|c|c.is_ascii_alphanumeric()||c==b'-')) else{
        eprintln!("V3 INVALID need unique --run");
        return false;
    };
    let Some(home)=std::env::var_os("HOME") else{return false;};
    let dir=PathBuf::from(home).join("Documents/SkyTrials").join(label);
    // Only touch a fresh directory just created by Trial. Never invalidate a previous run.
    if !trial || dir.is_symlink() || !std::fs::read_dir(&dir).is_ok_and(|mut d|d.next().is_none()) {
        eprintln!("V3 INVALID missing trial or reused run directory");
        return false;
    }
    if arm()!=Arm::VO || count("--experiment219")!=1 || value("--experiment219")!=Some("VO") ||
       count("--duo")!=1 || value("--duo")!=Some("nora-stages") ||
       count("--v3-proof")!=1 || hiz>usize::from(HAS_VB) {
        invalid(&dir,"need VO nora-stages --v3-proof, optional --v3-hiz on V-B build only");
        return false;
    }
    RUN.set(Run{label:label.to_owned(),dir,hiz}).is_ok()
}
pub(super) fn requested()->bool{ RUN.get().is_some() && !CLOSED.load(Ordering::Acquire) }
pub(super) fn abort(why:&str){
    if let Some(run)=RUN.get(){
        if !CLOSED.swap(true,Ordering::AcqRel){invalid(&run.dir,why);}
    }
}

fn snapshot(city:&[Geometry])->Result<Vec<Page>,String>{
    if city.first().is_none_or(|m|m.facade) {return Err("missing base survey".into());}
    let mut out=Vec::with_capacity(audit::FROZEN.len());
    for (page,m) in city.iter().enumerate().skip(1){
        if !m.facade || m.cuts219().is_none() {return Err(format!("invalid compact page {page}"));}
        out.push(Page{generation:m.generation219(),tiles:m.scenery.len(),indices:m.len,width:m.index_bytes219()});
    }
    audit::inventory(&out)?;
    Ok(out)
}

impl Drop for Probe{
    fn drop(&mut self){
        if !self.sealed() && requested(){self.fail("probe dropped before seal");}
    }
}

impl Probe {
    pub(super) fn sealed(&self) -> bool {
        self.serial == FRAMES
    }

    pub(super) fn open(d: &DeviceRef) -> Option<Self> {
        if !requested() {return None;}
        let run=RUN.get()?;
        let open = || -> Result<Self, String> {
            let dir=run.dir.clone();
            let label=&run.label;
            let hiz=run.hiz;
'''+s[s.index('            let _ = d;'):]
s=s.replace('            let mut rows =','''            let mut pages=BufWriter::new(File::create_new(dir.join("v3.pages.csv")).map_err(io)?);
            writeln!(pages,"serial,page,generation,parents,indices,width,selected").map_err(io)?;
            let mut rows =''')
s=s.replace('plane,samples"','plane,samples,generation"').replace('                rows,\n                groups,','                uploads:Vec::new(),\n                pages,\n                rows,\n                groups,')
s=s.replace('open().map_err(|e| eprintln!("V3 INVALID setup: {e}")).ok()', 'open().map_err(|e|abort(&format!("setup: {e}"))).ok()')
s=s.replace('        slots: Vec<Slot>,','        slots: Vec<Slot>,\n        parents: &[(usize,usize,std::ops::Range<u32>)],')
s=s.replace('''        let totals = audit::validate(&slots)?;
        let color = texture(d, size, COLOR, false).ok_or("probe color")?;''','''        let pages=snapshot(city)?;
        if self.serial!=0 && pages!=self.uploads {return Err("upload changed within frozen run".into());}
        let totals=audit::coverage(&pages,parents,&slots)?;
        let mut selected=vec![0usize;pages.len()];
        for (page,_,_) in parents {selected[*page-1]+=1;}''')
s=s.replace('            &color,\n','').replace('            visit_matched: false,','            visit_matched: false,\n            pages,selected,')
s=s.replace('stats: Stats)', 'stats: Stats, city:&[Geometry])')
s=s.replace('        let serial = self.serial + 1;', '''        let serial = self.serial + 1;
        if snapshot(city)?!=p.pages || !(1..=3).contains(&stats.library) {
            return Err(format!("stale geometry or wrong library at {serial}"));
        }
        if self.serial==0 {self.uploads=p.pages.clone();}
        for (i,page) in p.pages.iter().enumerate(){
            writeln!(self.pages,"{serial},{},{},{},{},{},{}",i+1,page.generation,page.tiles,page.indices,page.width,p.selected[i]).map_err(io)?;
        }''')
s=s.replace('{},{n}"','{},{n},{}"').replace('                    s.plane\n','                    s.plane,p.pages[s.page-1].generation\n')
s=s.replace('        self.groups.flush().map_err(io)?;','        self.pages.flush().map_err(io)?;\n        self.groups.flush().map_err(io)?;')
s=s.replace('        self.serial = serial;\n        if serial == FRAMES {','        if serial == FRAMES {').replace('            file.sync_all().map_err(io)?;\n        }','            file.sync_all().map_err(io)?;\n            CLOSED.store(true,Ordering::Release);\n        }\n        self.serial=serial;')
s=s.replace('        let _ = self.rows.flush();','        let _ = self.pages.flush();\n        let _ = self.rows.flush();')
s=s[:s.index('        let _ = File::create_new(self.dir.join("v3.invalid"))')]+'''        abort(&format!("after={} {why}", self.serial));
'''+s[s.index('        self.pending = None;'):]
s=s.replace('    color: &TextureRef,\n','').replace('    let mut buffers = Vec::new();','''    let (facade,sky)=pipes.v3_depth.as_ref().ok_or("missing V3 depth pipeline")?;
    if slots.is_empty() || depth.width()!=u64::from(size[0]) || depth.height()!=u64::from(size[1]) ||
        depth.pixel_format()!=DEPTH || depth.sample_count()!=1 {return Err("invalid depth witness".into());}
    let mut buffers = Vec::new();''')
s=s[:s.index('        let c = pass')]+s[s.index('        let z = pass'):]
s=s.replace('(&pipes.facade)','(facade)').replace('(&pipes.sky)','(sky)').replace('n.div_ceil(GROUP).max(1)','n.div_ceil(GROUP)')
p.write_text(s)
p=Path("v3_vb.rs")
s=p.read_text().replace('        color: &TextureRef,\n','').replace('            color,\n','').replace('return Ok(None);','return Err("empty V-B frame".into());')
s=s.replace('''            if !slots.is_empty() {
                return Err("missing V-B frame".into());
            }
            // The matching VA heartbeat for this serial still has both controls.
            return self.log.flush().map_err(io);''','''            return Err("missing V-B frame".into());''')
s=s.replace('        let mut log =','        let generation=ticket()?;\n        let mut log =').replace('generation: ticket()?,','generation,').replace('let solid =','let target =').replace('solid as u8','target as u8').replace('                    solid,','                    target,')
p.write_text(s)
