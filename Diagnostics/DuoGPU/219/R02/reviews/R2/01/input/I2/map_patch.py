"""Optional standalone diagnostic overlay. Assemble after C03 R2 in a private D/work clone."""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/'patch.py'))
D=P['D']
RENDER=P['RENDER']
GEOMETRY=P['APPLE']+'geometry.rs'
INPUTS=P['APPLE']+'inputs.rs'
HOST=P['HOST']+'duo-map-cut.py'
FILES=(RENDER,GEOMETRY,INPUTS,HOST)
EDITS={
 RENDER:[
  ('        let d = Device::system_default().ok_or("Metal unavailable")?;',
   '''        map_cut219::init();
        let d = Device::system_default().ok_or("Metal unavailable")?;'''),
  ('                    self.scene = Some(s);','''                    self.scene = Some(s);
                    map_cut219::ready();'''),
  ('        if self.submitted.len() >= IN_FLIGHT {','''        let map_start = map_cut219::draw(v.map && trial.is_none() && session.is_none());
        let mut map_encode_ms = 0.;
        if self.submitted.len() >= IN_FLIGHT {
            if map_start.is_some() { map_cut219::event("skip",serde_json::json!({"reason":"in_flight"})); }'''),
  ('                t.sample218=scene.experiment218;\n            }','''                t.sample218=scene.experiment218;
            }
            if map_start.is_some() { map_encode_ms=before.elapsed().as_secs_f64()*1000.; }'''),
  ('        let Some(drawable) = self.layer.next_drawable() else {','''        let Some(drawable) = self.layer.next_drawable() else {
            if map_start.is_some() { map_cut219::event("skip",serde_json::json!({"reason":"drawable"})); }'''),
  ('        let base = fx.map_or(&*s.targets.color, |f| f.encode(cmd, &s.targets.color));',
   '''        let map_wait = map_start.map(|_|acquire.elapsed().as_secs_f64()*1000.);
        let base = fx.map_or(&*s.targets.color, |f| f.encode(cmd, &s.targets.color));'''),
  ('        cmd.present_drawable(drawable);','''        let map_row = map_start.and_then(|start|map_cut219::capture(Some(start),self.scene.as_ref(),
            cmd,drawable,&v,input,out,fx.is_some(),self.d.current_allocated_size(),map_encode_ms,map_wait.unwrap_or_default()));
        cmd.present_drawable(drawable);
        let map_stamp=map_row.as_ref().and_then(|_|map_cut219::begin());'''),
  ('        self.ui.used_by(cmd);','''        self.ui.used_by(cmd);
        map_cut219::submitted(map_row,map_stamp);''')
 ],
 GEOMETRY:[
  ('use super::render::buffer;', 'use super::render::{buffer,map_cut219};'),
  ('                    if tx.send((id, world::detailed_map(id, bake, ATLAS))).is_err() {',
   '''                    let started=map_cut219::begin();
                    let tile=world::detailed_map(id,bake,ATLAS);
                    if let Some(t)=started {
                        map_cut219::event("expand",serde_json::json!({"tile":id,"start_s":t,"charged_bytes":cost(&tile)}));
                    }
                    if tx.send((id, tile)).is_err() {'''),
  ('        match Geometry::upload(d, m) {','''        let upload_start=map_cut219::begin();
        match Geometry::upload(d, m) {'''),
  ('                self.limit = self.bytes;\n            }\n        }','''                self.limit = self.bytes;
            }
        }
        if let Some(t)=upload_start {
            map_cut219::event("upload",serde_json::json!({"tile":id,"start_s":t,"charged_bytes":size,
                "ok":self.active.contains_key(&id)}));
        }'''),
  ('        self.uploaded = (0, 0);\n        if self.stopped {','''        let map_start=map_cut219::begin();
        self.uploaded = (0, 0);
        if self.stopped {
            if map_start.is_some(){map_cut219::event("invalid",serde_json::json!({"reason":"terrain stopped"}));}'''),
  ('            self.step(d, tiles, p, v, true);\n        }','''            self.step(d, tiles, p, v, true);
        }
        if let Some(t)=map_start {
            let missing:Vec<_>=self.candidates.iter().filter_map(|(id,_)|
                (!self.active.contains_key(id)).then_some(*id)).collect();
            map_cut219::event("stream",serde_json::json!({"start_s":t,"jobs":self.jobs.len(),
                "missing":missing,"active":self.active.len(),"wanted":self.candidates.len(),"pending":self.pending(),
                "uploads":self.uploaded.0,"charged_bytes":self.uploaded.1,"resident_bytes":self.bytes,
                "settle":settle,"stopped":self.stopped}));
        }'''),
  ('                self.jobs.insert(id);','''                self.jobs.insert(id);
                if map_cut219::begin().is_some(){map_cut219::event("request",serde_json::json!({"tile":id}));}''')
 ],
 INPUTS:[
  ('    let row = w as usize * texel;', '''    let started=super::render::map_cut219::begin();
    let row = w as usize * texel;'''),
  ('    Ok(tex)\n}', '''    if let Some(t)=started {
        super::render::map_cut219::event("texture",serde_json::json!({"start_s":t,"name":name,
            "bytes":data.len(),"w":w,"h":h}));
    }
    Ok(tex)
}''')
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
        elif 'mod map_cut219' in source or '// I2-220 postcommit' not in source:
            raise ValueError('Requires an assembled R2 I2 render hook without map overlay')
    for old,new in (reversed(EDITS[name]) if undo else EDITS[name]):
        source=P['sub'](source,new if undo else old,old if undo else new)
    return source+tail if name==RENDER and not undo else source


def change(root,undo):
    root=Path(root).absolute()
    if (D/'work') not in root.parents or root.resolve(strict=True)!=root or '..' in root.parts:
        raise ValueError('Expected private clone in D/work')
    if 'fn load_json(' not in (root/P['APPLE']/'lab218.rs').read_text():
        raise ValueError('Requires R2 C03 load hook')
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
