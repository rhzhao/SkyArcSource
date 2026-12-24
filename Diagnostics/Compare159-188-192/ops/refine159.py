from pathlib import Path
p=Path(__file__).with_name("extend159b.py")
s=p.read_text()
def edit(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
edit("save(m/'mobile.rs',[","""save(m/'mobile.rs',[
 ('Err(wgpu::SurfaceError::Lost | wgpu::SurfaceError::Outdated) => {', 'Err(wgpu::SurfaceError::Lost | wgpu::SurfaceError::Outdated) => { if lab {survey::arc_lab_missed(0); }'),
 ('Err(wgpu::SurfaceError::Timeout | wgpu::SurfaceError::Other) => {', 'Err(wgpu::SurfaceError::Timeout | wgpu::SurfaceError::Other) => { if lab {survey::arc_lab_missed(0); }'),""")
edit('cold_photo: Option<Row>,','cold_photos: Vec<Row>,')
edit('cold_photo: None,','cold_photos: Vec::new(),')
edit('let cold=self.cursor==0 && self.cold_photo.is_none();','let cold=(self.cursor==0 || self.order[self.cursor-1]/LEGS.len()!=self.order[self.cursor]/LEGS.len()) && self.cold_photos.len()<=self.cursor/LEGS.len();')
edit('self.cold_photo=Some(self.frames.pop()', 'self.cold_photos.push(self.frames.pop()')
edit('if let Some(row)=&self.cold_photo {','if !self.cold_photos.is_empty() {')
edit('self.path.join("warmup/flight.csv"),std::slice::from_ref(row)','self.path.join("warmup/flight.csv"),&self.cold_photos')
edit('wgpu::hal::metal::lab_meter::begin(&dev,&t.path).expect("stage counters");','''if let Err(e)=wgpu::hal::metal::lab_meter::begin(&dev,&t.path){
                    t.interrupted=true; t.flushed=true;
                    eprintln!("Duo save error stage counters: {e}");
                    return false;
                }''')
edit('if tiles.unsettled(){eprintln!("Duo static tiles still pending");}', 'if tiles.unsettled(){eprintln!("Duo static tiles still pending");}')
p.with_name('extend159c.py').write_text(s)
p=p.with_name('capture.py');s=p.read_text()
edit("    kind={1:", "    if period is not None:period=int(period)\n    kind={1:")
edit("    sizes=set(",'''    if mode in ('photos','stages'):
        assert not any(int(r['streaming']) for r in rows), 'unsettled terrain'
        assert 'Duo static tiles still pending' not in (p/'launch.log').read_text(errors='replace')
    sizes=set(''')
p.write_text(s)
