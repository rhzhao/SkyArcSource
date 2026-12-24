"""I2 R8 optional observation in an isolated C03 R8 diagnostic clone. No public writes."""
from pathlib import Path
import runpy

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/'patch.py'))
D=P['D']
RENDER=P['RENDER']
LAB=P['APPLE']+'lab218.rs'
EDITS=(
    ('    pending: Receiver<Scene>,','    pending: Receiver<(Scene, u64)>,'),
    ('                            let _ = tx.send(scene);',
     '''                            // I2 R8: get the generation on this build's worker, never on the receiver.
                            let build219 = super::lab218::build_gen();
                            let _ = tx.send((scene, build219));'''),
    ('                Ok(s) => {\n                    self.scene = Some(s);',
     '                Ok((s, _build219)) => {\n                    self.scene = Some(s);'),
    ('                        scene.display_queue(&self.q);',
     '''                        scene.display_queue(&self.q);
                        if use_ticket219::active() { super::lab218::installed(_build219); }'''),
    ('                scene.cancel_uploads(cmd);',
     '''                if use_ticket219::active() { super::lab218::use_dropped(&scene.experiment218); }
                scene.cancel_uploads(cmd);'''),
    ('        cmd.present_drawable(drawable);',
     '''        let ticket219 = self.scene.as_ref().filter(|_| use_ticket219::active())
            .map(|scene| use_ticket219::arm(cmd,drawable,scene.experiment218));
        cmd.present_drawable(drawable);'''),
    ('        // Track only committed work;',
     '''        if let Some(ticket) = ticket219 { ticket.submitted(); }
        // Track only committed work;'''),
)
MODULE='\n'+(HERE/'use_ticket.rs').read_text()


def transform(render,undo=False):
    if 'map_cut219::init();' in render:
        raise ValueError('Separate use and map diagnostic builds required')
    if undo:
        if not render.endswith(MODULE):
            raise ValueError('Damaged use receipt hooks')
        render=render[:-len(MODULE)]
    for old,new in (reversed(EDITS) if undo else EDITS):
        render=P['sub'](render,new if undo else old,old if undo else new)
    if not undo:
        anchors=('match Scene::build(&worker,','let build219 = super::lab218::build_gen();',
                 'tx.send((scene, build219))','Ok((s, _build219))','self.scene = Some(s);',
                 'scene.display_queue(&self.q);','super::lab218::installed(_build219);',
                 'let Some(drawable) = self.layer.next_drawable() else {',
                 'super::lab218::use_dropped(&scene.experiment218);','scene.cancel_uploads(cmd);',
                 'cmd.present_drawable(drawable);','// I2-219 submission',
                 '// I2-220 postcommit','t.committed219();',
                 'ticket.submitted();','// Track only committed work;')
        pos=[render.index(key) for key in anchors]
        if (any(render.count(key)!=1 for key in anchors) or pos!=sorted(pos)
                or render[pos[-5]:pos[-4]].count('cmd.commit();')!=1):
            raise ValueError('Observation does not bracket real installation and commit')
    return render if undo else render+MODULE


def change(root,undo):
    root=Path(root).absolute()
    work=D/'work'
    if (work not in root.parents or root.resolve(strict=True)!=root
            or root.relative_to(work).parts[0].casefold() in ('app','dry222a','mix-dry222a')):
        raise ValueError('Expected private diagnostic clone')
    path=root/RENDER
    for p in (path,root/LAB):
        if p.resolve(strict=True)!=p or not p.is_file() or p.stat().st_nlink!=1:
            raise ValueError('Unsafe observation input')
    if not undo:
        lab=(root/LAB).read_text()
        for marker in ('thread_local!', 'static THIS_GEN:', 'pub(super) fn build_gen()',
                       'pub(super) fn installed(', 'pub(super) fn use_dropped(', 'pub(super) fn use_submitted(',
                       'pub(super) fn use_completed(', 'pub(super) fn use_presented(', 'pub(super) fn latest_started(',
                       'pub(super) fn building_gen(', 'pub(super) fn constructed('):
            if marker not in lab:
                raise ValueError('Requires C03 R8 worker generation and use hooks')
    before=path.read_bytes().decode()
    after=transform(before,undo)
    if transform(after,not undo)!=before:
        raise ValueError('Observation rollback mismatch')
    P['atomic_write'](path,after)


def apply(root):
    change(root,False)


def revert(root):
    change(root,True)
