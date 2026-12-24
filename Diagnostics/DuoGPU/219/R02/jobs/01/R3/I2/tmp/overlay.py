from pathlib import Path
p=Path('map_patch.py')
s=p.read_text().replace('R2','R3').replace('FILES=(RENDER,GEOMETRY,INPUTS,HOST)',"""WINDOW=P['APPLE']+'host.rs'
NOTES=P['APPLE']+'notes.rs'
FILES=(RENDER,GEOMETRY,INPUTS,WINDOW,NOTES,HOST)""")
s=s.replace('map_cut219::draw(v.map && trial.is_none() && session.is_none())','''map_cut219::draw(v.map && trial.is_none() && session.is_none(),
            !v.map && trial.is_none() && session.is_some_and(|s|s.live && s.demo==0 && !s.is_quad() && !s.is_arc49()));'''.rstrip(';'))
for reason in ['in_flight','drawable']:
    s=s.replace('map_cut219::event("skip",serde_json::json!({"reason":"'+reason+'"}))','map_cut219::event(map_cut219::Event::Skip{reason:"'+reason+'"})')
s=s.replace('map_cut219::capture(Some(start),','map_cut219::capture(start,').replace('''        cmd.present_drawable(drawable);
        let map_stamp=map_row.as_ref().and_then(|_|map_cut219::begin());''','''        let map_stamp=map_row.as_ref().and_then(|_|map_cut219::begin());
        cmd.present_drawable(drawable);''')
s=s.replace('map_cut219::event("expand",serde_json::json!({"tile":id,"start_s":t,"charged_bytes":cost(&tile)}));','map_cut219::event(map_cut219::Event::Expand{tile:id,start_s:t,charged_bytes:cost(&tile)});')
s=s.replace('''map_cut219::event("upload",serde_json::json!({"tile":id,"start_s":t,"charged_bytes":size,
                "ok":self.active.contains_key(&id)}));''','''map_cut219::event(map_cut219::Event::Upload{tile:id,start_s:t,charged_bytes:size,
                ok:self.active.contains_key(&id)});''')
s=s.replace('map_cut219::event("invalid",serde_json::json!({"reason":"terrain stopped"}))','map_cut219::invalid("terrain stopped")')
a=s.index('            let missing:Vec')
b=s.index('\n        }',a)
s=s[:a]+'''            let missing=map_cut219::Missing::collect(self.candidates.iter().filter_map(|(id,_)|
                (!self.active.contains_key(id)).then_some(*id)));
            map_cut219::event(map_cut219::Event::Stream{start_s:t,jobs:self.jobs.len(),
                missing,active:self.active.len(),wanted:self.candidates.len(),pending:self.pending(),
                uploads:self.uploaded.0,charged_bytes:self.uploaded.1,resident_bytes:self.bytes,
                settle,stopped:self.stopped});'''+s[b:]
s=s.replace('map_cut219::event("request",serde_json::json!({"tile":id}))','map_cut219::event(map_cut219::Event::Request{tile:id})')
s=s.replace(' INPUTS:[', ''' INPUTS:[
  ('    name: &str,', "    name: &'static str,"),''')
s=s.replace('''super::render::map_cut219::event("texture",serde_json::json!({"start_s":t,"name":name,
            "bytes":data.len(),"w":w,"h":h}));''','''super::render::map_cut219::event(super::render::map_cut219::Event::Texture{
            start_s:t,name,bytes:data.len(),w,h});''')
s=s.replace('\n}\n\n\ndef transform',"""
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


def transform""")
p.write_text(s)
p=Path('duo-nora.py')
s=p.read_text().replace("    fields.append(lab['resources'])", """    fields.append(lab['resources'])
    if 'content' in lab or 'seal_version' in lab:
        require(lab.get('seal_version')==2 and re.fullmatch('[0-9a-f]{16}',lab.get('content','')),
                'Missing scene content or wrong seal version')
        fields.append(lab['content'])""")
s=s.replace("    modern=meta['build']>=220","""    modern=meta['build']>=220
    if meta['build']>=221:
        require(lab.get('seal_version')==2,'Missing v2 seal')""")
s=s.replace("                library_sha256=sha, resources=lab['resources'])","                library_sha256=sha, resources=lab['resources'],content=lab.get('content'),seal=lab.get('seal'))")
p.write_text(s)
