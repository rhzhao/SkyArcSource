"""I1 R5. C03 calls apply_hooks after I2.apply_hooks. No actions on import."""
from pathlib import Path
import hashlib
import json
import os

HERE = Path(__file__).resolve().parent
D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
APPLE = Path('graphics/src/apple')
PIN = {
    'mod.rs': '141b5213a7b386510e00de4c33deb4d40d07b2f7dd8657c53efd283e046d59ae',
    'ui.rs': '06d70efdeeb146c5617e4d0abe3d65352f5656cb1675ce0c65e8546e31e20a46',
    'host.rs': 'd5d1abedb778e347848a2339da4ba5014e00556e6a255beac11dc21d94dfee43',
    'render.rs': '0b7255fa869ecfae01d9d0e8aa4b10f0c3a34d09b927949d0a5c24beb9c27479',
}
FILES = ('meter.rs', 'meter/plan.rs', 'meter/platform.rs', 'meter/verify.rs', 'meter/report.rs',
         'meter/worker.rs', 'meter/panel.rs', 'meter/meter.metal', 'meter/sha.in')
EDITS = {
    'ui.rs': (
        ('// ------------------------------------------------------------------ menu ----',
         '''// ------------------------------------------------------------------ menu ----

#[cfg(target_os = "ios")]
include!("meter/panel.rs");'''),
        ('    // Left-weighted scrim keeps the scene visible on the right.',
         '''    #[cfg(target_os = "ios")]
    if let Some(page) = s.meter.as_deref() {
        return meter_page(c, page, (l, t, r, b));
    }
    // Left-weighted scrim keeps the scene visible on the right.'''),
        ('    // Top-right status.',
         '''    #[cfg(target_os = "ios")]
    c.button(
        R::new(w - r - 104. * k, t + 42. * k, 104. * k, 44. * k),
        "开发者", 14., if s.loading { Style::Disabled } else { Style::Plain },
        (!s.loading).then_some(Action::Meter(super::meter::Button::Developer)),
    );
    // Top-right status.'''),
    ),
    'mod.rs': (
        ('mod trial;', '''mod trial;
#[cfg(target_os = "ios")]
mod meter;'''),
        ('enum Action {\n    Home,', '''enum Action {
    #[cfg(target_os = "ios")]
    Meter(meter::Button),
    Home,'''),
        ('struct Ui {\n    regions:', '''struct Ui {
    #[cfg(target_os = "ios")]
    meter: Option<std::sync::Arc<meter::Page>>,
    regions:'''),
        ('struct Client {\n    gpu:', '''struct Client {
    #[cfg(target_os = "ios")]
    meter: Option<Box<meter::Panel>>,
    gpu:'''),
        ('        let mut c = Self {\n            gpu:', '''        let mut c = Self {
            #[cfg(target_os = "ios")]
            meter: None,
            gpu:'''),
        ('        if args.iter().any(|s| s == "--map") {', '''        #[cfg(target_os = "ios")]
        if c.meter_launch(&args) {
            return c;
        }
        if args.iter().any(|s| s == "--map") {'''),
        ('    fn active(&mut self, on: bool) {\n        self.active = on;', '''    fn active(&mut self, on: bool) {
        #[cfg(target_os = "ios")]
        if !on {
            self.meter_stop("background");
        }
        self.active = on;'''),
        ('    fn action(&mut self, a: Action) {\n        use Action::*;', '''    fn action(&mut self, a: Action) {
        #[cfg(target_os = "ios")]
        match a {
            Action::Meter(b) => return self.meter_action(b),
            _ if self.meter.is_some() => return,
            _ => {}
        }
        use Action::*;'''),
        ('        // One pass through the live presentation path. No annotation writes.',
         '''        #[cfg(target_os = "ios")]
        if self.meter.is_some() && self.meter_tick() {
            return;
        }
        // One pass through the live presentation path. No annotation writes.'''),
        ('            self.trial.as_mut().filter(|_| fly),\n        );', '''            self.trial.as_mut().filter(|_| fly),
            #[cfg(target_os = "ios")]
            self.meter.as_ref().and_then(|p| p.notice.as_ref()),
        );'''),
    ),
    'host.rs': (
        ('impl ApplicationHandler for Host {\n    fn resumed', '''impl ApplicationHandler for Host {
    #[cfg(target_os = "ios")]
    fn memory_warning(&mut self, _: &ActiveEventLoop) {
        // I1 meter memory
        if let Some(c) = self.client.as_ref() {
            c.meter_stop("memory");
        }
    }

    fn resumed'''),
    ),
    'render.rs': (
        ('    pub fn ready(&self) -> bool {', '''    #[cfg(target_os = "ios")]
    pub(super) fn meter_streaming(&self) -> bool {
        self.scene.as_ref().is_some_and(|scene| scene.streaming())
    }
    pub fn ready(&self) -> bool {'''),
        ('        mut trial: Option<&mut super::trial::Trial>,\n    ) -> bool {',
         '''        mut trial: Option<&mut super::trial::Trial>,
        #[cfg(target_os = "ios")] meter_notice: Option<&super::meter::Notice>,
    ) -> bool {'''),
        ('        cmd.present_drawable(drawable);',
         '''        #[cfg(target_os = "ios")]
        if let Some(notice) = meter_notice.filter(|_| self.scene.is_some() && session.is_none() && !v.map) {
            // Loading shells never arm or defer the first 3D receipt.
            if self.ui.pending.is_none() {
                notice.attach(drawable, out);
            } else {
                // A submitted drawable with a pending HUD is not a menu receipt.
                notice.unsubmitted();
            }
        }
        cmd.present_drawable(drawable);'''),
    ),
}

# C03 checks all per-file markers before deciding that the hooks exist.
# These tokens survive unrelated V3/G1 and map insertions around our sites.
HOOK_MARKERS = {
    str(APPLE/'mod.rs'): ['mod meter;', 'Meter(meter::Button),',
        'meter: Option<std::sync::Arc<meter::Page>>', 'meter: Option<Box<meter::Panel>>',
        'meter: None,', 'if c.meter_launch(&args)', 'self.meter_stop("background")',
        'return self.meter_action(b)', 'self.meter.is_some() && self.meter_tick()',
        'self.meter.as_ref().and_then(|p| p.notice.as_ref())'],
    str(APPLE/'host.rs'): ['// I1 meter memory','c.meter_stop("memory")'],
    str(APPLE/'render.rs'): ['fn meter_streaming(', 'meter_notice: Option<&super::meter::Notice>',
        'notice.attach(drawable, out);', 'notice.unsubmitted();',
        'meter_notice.filter(|_| self.scene.is_some() && session.is_none() && !v.map)'],
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def transform(name, text, undo=False):
    """Exact, reversible text transformation. Also used by the offline checks."""
    changes = EDITS[name]
    if undo:
        changes = [(after, before) for before, after in reversed(changes)]
    for old, new in changes:
        if text.count(old) != 1:
            raise ValueError(f'I1 anchor drift {name}: {old[:60]!r}')
        text = text.replace(old, new)
    return text

def frozen(name, text):
    """Require the pinned baseline for UI and offline provenance checks."""
    if sha(text.encode()) != PIN[name]:
        raise ValueError('I1 requires frozen 218 source: '+name)

def hooks_source(name, text, undo):
    # V1 and I2 may own adjacent changes. Only exact, unique, reversible
    # anchors are ours. Reject a partial installation before writing anything.
    counts = [text.count(new) for _, new in EDITS[name]]
    if all(count == 1 for count in counts):
        before = transform(name, text, True)
        if transform(name, before) != text:
            raise ValueError('I1 inconsistent hooks: '+name)
        return before if undo else text
    if any(counts) or undo:
        raise ValueError('I1 incomplete hooks: '+name)
    after = transform(name, text)
    if transform(name, after, True) != text:
        raise ValueError('I1 non-reversible hooks: '+name)
    return after

def payload():
    parts = {n:(HERE/n).read_bytes() for n in FILES}
    metal = parts['meter/meter.metal']
    if sha(metal) != 'cec2f9e30f0c87b2e3c5048bd558495bf3e80498b4ff85c6c191e3c9cf05f802':
        raise ValueError('I1 MSL drift')
    shas = [sha(f'#define METER_RT {i}\n'.encode()+metal) for i in (0,1)]
    if json.loads(parts['meter/sha.in'].decode().replace(',\n]', '\n]')) != shas:
        raise ValueError('I1 compiled-source fingerprint mismatch')
    return parts

def private(root):
    root = Path(root).absolute()
    if root.resolve(strict=True) != root:
        raise ValueError('I1 requires a direct clone path')
    work = D/'work'
    if work not in root.parents or work.resolve() != work:
        raise ValueError('I1 only edits clones below D/work')
    apple = root/APPLE
    if not apple.is_dir() or apple.resolve() != apple:
        raise ValueError('I1 missing or linked Apple source')
    for name in (*PIN, *FILES):
        path = apple/name
        if path.is_symlink() or path.resolve() != path or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1)):
            raise ValueError(f'I1 unsafe clone entry: {name}')
    return apple

def check_hook_set(sources, require_installed):
    """Never silently fill a missing file of an earlier hooks installation."""
    counts = [sources[name].count(token)
              for name,tokens in HOOK_MARKERS.items() for token in tokens]
    if all(n == 1 for n in counts):
        return True
    if any(counts) or require_installed:
        raise ValueError("I1 incomplete or duplicate cross-file hooks")
    return False

def change(root, hooks, undo):
    apple = private(root)
    sources = payload()
    for name, data in sources.items():
        dst = apple/name
        expected = data if hooks or undo else None
        if (dst.read_bytes() if dst.exists() else None) != expected:
            raise ValueError('I1 payload drift or duplicate operation: '+name)
    if hooks:
        check_hook_set({rel: (Path(root)/rel).read_text() for rel in HOOK_MARKERS}, undo)
    changes = {}
    for name in (('mod.rs','host.rs','render.rs') if hooks else ('ui.rs',)):
        path = apple/name
        old = path.read_bytes().decode()
        if hooks:
            new = hooks_source(name, old, undo)
        else:
            new = transform(name, old, undo)
            frozen(name, new if undo else old)
        if new != old:
            changes[path] = new.encode()
    if not hooks and undo and check_hook_set(
            {rel: (Path(root)/rel).read_text() for rel in HOOK_MARKERS}, False):
        raise ValueError('undo I1 hooks before removing the module')
    if not hooks and not undo:
        (apple/'meter').mkdir(exist_ok=True)
        changes.update({apple/name:data for name,data in sources.items()})
    for path in changes:
        staging = path.with_name(path.name+'.i1-new')
        if staging.exists() or staging.is_symlink():
            raise ValueError('I1 staging collision: ' + str(staging))
    tmp = {}
    originals = {p: p.read_bytes() if p.exists() else None for p in changes}
    replaced = []
    try:
        for path, data in changes.items():
            staging = path.with_name(path.name+'.i1-new')
            with staging.open('xb') as f:
                tmp[path] = staging
                f.write(data)
        for path, staging in tmp.items():
            os.replace(staging, path)
            tmp[path] = None  # rename consumed this name, another owner can reuse it
            replaced.append(path)
    except BaseException:
        for path in reversed(replaced):
            # Never overwrite another writer's change on rollback.
            if path.is_symlink() or path.read_bytes() != changes[path]:
                raise ValueError('I1 concurrent change, rollback blocked: '+str(path))
            if originals[path] is None:
                path.unlink()
            else:
                staging = path.with_name(path.name+'.i1-new')
                with staging.open('xb') as f:
                    tmp[path] = staging
                    f.write(originals[path])
                os.replace(staging, path)
                tmp[path] = None
        raise
    finally:
        for staging in tmp.values():
            if staging is not None and staging.exists() and not staging.is_symlink():
                staging.unlink()
    if not hooks and undo:
        for name in sources:
            (apple/name).unlink()  # only exact I1 payload, only explicit rollback
        folder = apple/'meter'
        if not any(folder.iterdir()):
            folder.rmdir()

def apply(root: Path):
    change(root,False,False)

def apply_hooks(root: Path):
    change(root,True,False)

def revert_hooks(root: Path):
    change(root,True,True)

def revert(root: Path):
    change(root,False,True)
