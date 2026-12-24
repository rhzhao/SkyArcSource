"""Separate R8 A map diagnostic, after map_patch only. Never a timing hook."""
from pathlib import Path
import use_patch as U
HERE=U.HERE
D=U.D
P=U.P
RENDER=U.RENDER
LAB=U.LAB
SLOT=(HERE/'cause_slot.rs').read_text()
EDITS=(
 U.EDITS[0],
 (U.EDITS[1][0],'                            let _ = tx.send((scene, map_cut219::built()));'),
 U.EDITS[2],
 (U.EDITS[3][0],U.EDITS[3][0]+'\n                        map_cut219::installed(_build219);'),
 ('        let mut map_encode_ms = 0.;','        let mut map_seed = None;\n        let mut map_encode_ms = 0.;'),
 ('            if map_start.is_some() { map_encode_ms=before.elapsed().as_secs_f64()*1000.; }',
  '''            if map_start.is_some() {
                map_encode_ms=before.elapsed().as_secs_f64()*1000.;
                let p = scene.experiment218;
                map_seed = map_cut219::encoded(v.map,p.gen,p.seq,p.library);
            }'''),
 ('map_cut219::capture(start,self.scene.as_ref(),','map_cut219::capture(start,map_seed,self.scene.as_ref(),'),
 ('    struct Recorder {',SLOT+'\n    struct Recorder {\n        launch: String,\n        build: u64,'),
 ('        let recorder = Recorder {','        let build = bundle_build();\n        let recorder = Recorder {\n            launch: startup_id(), build,'),
 ('            build: bundle_build(),','            build,'),
 ('            v["s"] = (*s).into();','            annotate(r,e,&mut v);\n            v["s"] = (*s).into();'),
 ('"event":"end","run":r.run,','"event":"end","run":r.run,"launch":r.launch,"build_count":lab218::latest_started(),"cause_bad":BAD.load(Acquire),'),
 ('"schema":2,"run":r.run,"build":build,','"schema":3,"run":r.run,"build":build,"launch":r.launch,'),
 ('        scene: Option<&Scene>,\n        cmd: &CommandBufferRef,','        seed: Option<Seed>,\n        scene: Option<&Scene>,\n        cmd: &CommandBufferRef,'),
 ('        if map || serial == 60 {','        let edge = bind(seed,map,serial,epoch,drawable_id,settle_epoch);\n        if map || serial == 60 {'),
 ('                event(Event::Present {','                if let Some(e) = edge { keep(&SHOW,e.child(6)); }\n                event(Event::Present {'),
 ('                event(Event::Complete {','                if let Some(e) = edge { keep(&GPU,e.child(5)); }\n                event(Event::Complete {'),
 ('    ) -> Option<Row> {','    ) -> Option<(Row, Option<Edge>)> {'),
 ('        Some(Row {','        Some((Row {'),
 ('            z: v.pose.p.z,\n        })','            z: v.pose.p.z,\n        },edge))'),
 ('pub(super) fn stamp(row: &mut Option<Row>) {\n        if let Some(row) = row',
  'pub(super) fn stamp(row: &mut Option<(Row, Option<Edge>)>) {\n        if let Some((row,_)) = row'),
 ('pub(super) fn submitted(row: Option<Row>) {\n        if let Some(row) = row',
  'pub(super) fn submitted(row: Option<(Row, Option<Edge>)>) {\n        if let Some((row,edge)) = row'),
 ('            let slot = &rec.slots[row.epoch - 1];','            if let Some(e) = edge { committed(e,rec.flight); }\n            let slot = &rec.slots[row.epoch - 1];'),
)


def transform(render,undo=False):
    if 'use_ticket219::' in render:
        raise ValueError('Isolated map clone only')
    for a,b in (reversed(EDITS) if undo else EDITS):
        render=P['sub'](render,b if undo else a,a if undo else b)
    if not undo:
        keys=['map_cut219::init();','match Scene::build(','tx.send((scene, map_cut219::built()))',
              'map_cut219::ready();','scene.display_queue(&self.q);','map_cut219::installed(_build219);',
              'scene.encode(','map_cut219::encoded(v.map','self.layer.next_drawable() else',
              'map_cut219::capture(start,map_seed','cmd.present_drawable(drawable);',
              '// I2-219 submission','// I2-220 postcommit','map_cut219::submitted(map_row);']
        p=[render.index(k) for k in keys]
        if p!=sorted(p) or any(render.count(k)!=1 for k in keys) or render[p[-3]:p[-2]].count('cmd.commit();')!=1:
            raise ValueError('Map causal boundary moved')
    return render


def change(root,undo):
    root=Path(root).absolute()
    work=D/'work'
    if (work not in root.parents or root.resolve(strict=True)!=root
            or root.relative_to(work).parts[0].casefold() in ('app','dry222a','mix-dry222a')):
        raise ValueError('Expected private diagnostic clone')
    path=root/RENDER
    for p in (path,root/LAB):
        if p.resolve(strict=True)!=p or not p.is_file() or p.stat().st_nlink!=1:
            raise ValueError('Unsafe input')
    if not undo:
        lab=(root/LAB).read_text()
        for name in ('latest_started','build_gen','building_gen','constructed','roster_json','seal'):
            if 'pub(super) fn '+name+'(' not in lab:
                raise ValueError('Missing R8 C03 '+name)
    src=path.read_bytes().decode()
    dst=transform(src,undo)
    if transform(dst,not undo)!=src:
        raise ValueError('Cause rollback mismatch')
    P['atomic_write'](path,dst)


def apply(root):
    change(root,False)


def revert(root):
    change(root,True)
