"""Optional standalone diagnostic overlay. Assemble after C03 R5 in a private D/work clone."""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/'patch.py'))
D=P['D']
RENDER=P['RENDER']
GEOMETRY=P['APPLE']+'geometry.rs'
INPUTS=P['APPLE']+'inputs.rs'
HOST=P['HOST']+'duo-map-cut.py'
WINDOW=P['APPLE']+'host.rs'
NOTES=P['APPLE']+'notes.rs'
FILES=(RENDER,GEOMETRY,INPUTS,WINDOW,NOTES,HOST)
EDITS={
 RENDER:[
  ('                Err(mpsc::TryRecvError::Disconnected) => {\n                    self.failed = true;',
   '                Err(mpsc::TryRecvError::Disconnected) => {\n                    map_cut219::invalid("scene failed");\n                    self.failed = true;'),
  ('                eprintln!("Metal render target allocation failed {input:?}");',
   '                eprintln!("Metal render target allocation failed {input:?}");\n                map_cut219::invalid("target allocation failed");'),
  ('        let d = Device::system_default().ok_or("Metal unavailable")?;',
   '''        map_cut219::init();
        let d = Device::system_default().ok_or("Metal unavailable")?;'''),
  ('                    self.scene = Some(s);','''                    self.scene = Some(s);
                    map_cut219::ready();'''),
  ('        if self.submitted.len() >= IN_FLIGHT {','''        let map_start = map_cut219::draw(v.map && trial.is_none() && session.is_none(),
            !v.map && trial.is_none() && session.is_some_and(|s|s.live && s.demo==0 && !s.is_quad() && !s.is_arc49()));
        let mut map_encode_ms = 0.;
        if self.submitted.len() >= IN_FLIGHT {
            if map_start.is_some() { map_cut219::event(map_cut219::Event::Skip{reason:"in_flight"}); }'''),
  ('                t.sample218=scene.experiment218;\n            }','''                t.sample218=scene.experiment218;
            }
            if map_start.is_some() { map_encode_ms=before.elapsed().as_secs_f64()*1000.; }'''),
  ('        let Some(drawable) = self.layer.next_drawable() else {','''        let Some(drawable) = self.layer.next_drawable() else {
            if map_start.is_some() { map_cut219::event(map_cut219::Event::Skip{reason:"drawable"}); }'''),
  ('        let base = fx.map_or(&*s.targets.color, |f| f.encode(cmd, &s.targets.color));',
   '''        let map_wait = map_start.map(|_|acquire.elapsed().as_secs_f64()*1000.);
        let base = fx.map_or(&*s.targets.color, |f| f.encode(cmd, &s.targets.color));'''),
  ('        cmd.present_drawable(drawable);','''        let mut map_row = map_start.and_then(|start|map_cut219::capture(start,self.scene.as_ref(),
            cmd,drawable,&v,input,out,fx.is_some(),self.d.current_allocated_size(),map_encode_ms,map_wait.unwrap_or_default()));
        map_cut219::stamp(&mut map_row);
        cmd.present_drawable(drawable);'''),
  ('        self.ui.used_by(cmd);','''        self.ui.used_by(cmd);
        map_cut219::submitted(map_row);''')
 ],
 GEOMETRY:[
  ('use super::render::buffer;', 'use super::render::{buffer,map_cut219};'),
  ('                    if tx.send((id, world::detailed_map(id, bake, ATLAS))).is_err() {',
   '''                    let started=map_cut219::begin();
                    let tile=world::detailed_map(id,bake,ATLAS);
                    if let Some(t)=started {
                        map_cut219::event(map_cut219::Event::Expand{tile:id,start_s:t,charged_bytes:cost(&tile)});
                    }
                    if tx.send((id, tile)).is_err() {'''),
  ("""            if keep[id] {
                self.upload(d, id, m);""","""            if !keep[id] && map_cut219::begin().is_some() {
                map_cut219::event(map_cut219::Event::Discard{tile:id,reason:"outside_plan",charged_bytes:cost(&m)});
            }
            if keep[id] {
                self.upload(d, id, m);"""),
  ("""            || self.bytes + size > self.limit
        {
            return;""","""            || self.bytes + size > self.limit
        {
            if map_cut219::begin().is_some() {
                let reason=if size==0 {"empty"} else if self.active.contains_key(&id) {"resident"}
                    else if self.active.len()>=SLOTS {"slots"} else {"budget"};
                map_cut219::event(map_cut219::Event::Discard{tile:id,reason,charged_bytes:size});
            }
            return;"""),
  ('        match Geometry::upload(d, m) {','''        let upload_start=map_cut219::begin();
        match Geometry::upload(d, m) {'''),
  ('                self.limit = self.bytes;\n            }\n        }','''                self.limit = self.bytes;
            }
        }
        if let Some(t)=upload_start {
            map_cut219::event(map_cut219::Event::Upload{tile:id,start_s:t,charged_bytes:size,
                ok:self.active.contains_key(&id)});
        }'''),
  ('        self.uploaded = (0, 0);\n        if self.stopped {','''        let map_start=map_cut219::begin();
        self.uploaded = (0, 0);
        if self.stopped {
            if map_start.is_some(){map_cut219::invalid("terrain stopped");}'''),
  ('            self.step(d, tiles, p, v, true);\n        }','''            self.step(d, tiles, p, v, true);
        }
        if let Some(t)=map_start {
            let missing=map_cut219::Missing::collect(self.candidates.iter().filter_map(|(id,_)|
                (!self.active.contains_key(id)).then_some(*id)));
            map_cut219::event(map_cut219::Event::Stream{start_s:t,jobs:self.jobs.len(),
                missing,active:self.active.len(),wanted:self.candidates.len(),pending:self.pending(),
                uploads:self.uploaded.0,charged_bytes:self.uploaded.1,resident_bytes:self.bytes,
                settle,stopped:self.stopped});
        }'''),
  ('                self.jobs.insert(id);','''                self.jobs.insert(id);
                if map_cut219::begin().is_some(){map_cut219::event(map_cut219::Event::Request{tile:id});}''')
 ],
 INPUTS:[
  ('    name: &str,', "    name: &'static str,"),
  ('    let row = w as usize * texel;', '''    let started=super::render::map_cut219::begin();
    let row = w as usize * texel;'''),
  ('    Ok(tex)\n}', '''    if let Some(t)=started {
        super::render::map_cut219::event(super::render::map_cut219::Event::Texture{
            start_s:t,name,bytes:data.len(),w,h});
    }
    Ok(tex)
}''')
 ],
 WINDOW:[
  ('            c.tick(w, h, scale);','''            super::render::map_cut219::before_tick(c);
            c.tick(w, h, scale);'''),
  ('        if let Some(value) = change {','''        if let Some(value) = change.filter(|_| !super::render::map_cut219::read_only()) {'''),
  ('            WindowEvent::Touch(t) => {','''            _ if super::render::map_cut219::read_only() => {}
            WindowEvent::Touch(t) => {'''),
  ('    fn suspended(&mut self, _: &ActiveEventLoop) {','''    fn suspended(&mut self, _: &ActiveEventLoop) {
        super::render::map_cut219::invalid("suspended");'''),
 ],
 NOTES:[
  ('        let loaded = std::fs::create_dir_all(&folder)', '''        use super::render::map_cut219 as cut;
        let loaded = (if cut::read_only() { Ok(()) } else { std::fs::create_dir_all(&folder) })'''),
  ('                if !file.exists() {','''                if !file.exists() {
                    if let Some(t)=cut::begin() {cut::event(cut::Event::Notes{
                        phase:"absent",start_s:t,bytes:0,ok:true});}'''),
  ('''                let data = std::fs::read(&file).map_err(|_| ())?;
                let book: Book = serde_json::from_slice(&data).map_err(|_| ())?;''','''                let start=cut::begin();
                let data=std::fs::read(&file);
                if let Some(t)=start {cut::event(cut::Event::Notes{phase:"read",start_s:t,
                    bytes:data.as_ref().map_or(0,Vec::len),ok:data.is_ok()});}
                let data=data.map_err(|_| ())?;
                let start=cut::begin();
                let book=serde_json::from_slice::<Book>(&data);
                if let Some(t)=start {cut::event(cut::Event::Notes{phase:"decode",start_s:t,
                    bytes:data.len(),ok:book.is_ok()});}
                let book=book.map_err(|_| ())?;'''),
  ('        notes.file = Some(file);','''        if cut::read_only() {
            if notes.protected { cut::invalid("notes unavailable"); }
            notes.protected=true;
        } else {notes.file=Some(file);}'''),
  ('    pub(super) fn export(&mut self) {','''    pub(super) fn export(&mut self) {
        if super::render::map_cut219::read_only() {return;}'''),
 ],
}


def transform(name,source,undo=False):
    if name==HOST:
        script=(HERE/'duo-map-cut.py').read_text()
        compile(script,name,'exec')
        if source!=(script if undo else None):
            raise ValueError('Map host script drift')
        return None if undo else script
    if name==RENDER:
        tail='\n'+(HERE/'map_cut219.rs').read_text()
        if undo:
            source=P['sub'](source,tail,'')
        elif 'mod map_cut219' in source or 'mod use_ticket219' in source or '// I2-220 postcommit' not in source:
            raise ValueError('Requires an clean I2 render hook without map/use overlay')
    for old,new in (reversed(EDITS[name]) if undo else EDITS[name]):
        source=P['sub'](source,new if undo else old,old if undo else new)
    return source+tail if name==RENDER and not undo else source


def change(root,undo):
    root=Path(root).absolute()
    if (D/'work') not in root.parents or root.relative_to(D/'work').parts[0].casefold() in ('app','mix-dry222a','dry222a') or root.resolve(strict=True)!=root or '..' in root.parts:
        raise ValueError('Expected private clone in D/work')
    lab=(root/P['APPLE']/'lab218.rs').read_text()
    if not all(a in lab for a in ('fn load_json(', 'fn content(', 'fn meta_json(', 'fn diag_on(', 'fn settle_begin(', 'fn settle_presented(', 'fn settle_state(')):
        raise ValueError('Requires R5 C03 load hook')
    plan=[]
    for name in FILES:
        path=root/name
        if path.is_symlink() or path.resolve()!=path or (path.exists() and path.stat().st_nlink!=1):
            raise ValueError('Unsafe map overlay file')
        src=path.read_text() if path.exists() else None
        target=transform(name,src,undo)
        if transform(name,target,not undo)!=src:
            raise ValueError('Map overlay not reversible')
        plan.append((path,target,src))
    done=[]
    try:
        for path,target,src in plan:
            if target is None:
                path.unlink()
            else:
                P['atomic_write'](path,target)
            done.append((path,src))
    except Exception:
        for path,src in reversed(done):
            if src is None:
                path.unlink(missing_ok=True)
            else:
                P['atomic_write'](path,src)
        raise


def apply(root):
    change(root,False)


def revert(root):
    change(root,True)
