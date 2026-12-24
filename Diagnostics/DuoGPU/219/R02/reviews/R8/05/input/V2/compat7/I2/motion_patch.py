"""Optional I2 R5 frame sequence. Apply after C03 / G1 / V3. No effects on import."""
from pathlib import Path
import os
import tempfile

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
TRIAL = 'graphics/src/apple/trial.rs'

PARSER = '''// I2 motion219: inclusive, zero-based, excluding the fixed lead.
fn parse_motion219(args: &[String], mode: &str) -> Result<Option<(usize, usize)>, ()> {
    let mut flags = args.iter().enumerate().filter(|(_, a)|
        matches!(a.as_str(),"--motion219"|"--motion") || a.starts_with("--motion219=") || a.starts_with("--motion="));
    let Some((pos, key)) = flags.next() else { return Ok(None) };
    if !matches!(key.as_str(),"--motion219"|"--motion") || flags.next().is_some() || mode != "nora-photos"
        || args.iter().any(|a| a.starts_with("--gp219") || matches!(a.as_str(),
            "--meter-recover" | "--v3-proof" | "--v3-hiz" | "--map-cut219"))
        || args.windows(2).any(|p| p[0] == "--experiment219" &&
            !matches!(p[1].as_str(), "A" | "VS" | "VO" | "V" | "G" | "GS" | "FS" | "F" | "F2"))
    {
        return Err(());
    }
    let (lo, hi) = args.get(pos + 1).ok_or(())?.split_once('-').ok_or(())?;
    let index = |s: &str| -> Result<usize, ()> {
        if !s.bytes().all(|b| b.is_ascii_digit()) { return Err(()) }
        s.parse::<usize>().map_err(|_| ())
    };
    let (lo, hi) = (index(lo)?, index(hi)?);
    if lo > hi || hi >= 630 || hi - lo >= 32 { return Err(()) }
    Ok(Some((lo, hi)))
}

'''

INDEX = '''    fn motion_index219(&self, frame: usize) -> Option<usize> {
        let (lo, hi) = self.motion219?;
        let index = frame.checked_sub((nora::LEAD * 30.) as usize)?;
        (lo..=hi).contains(&index).then_some(index)
    }
'''

EDITS = (
    ('pub(super) struct Trial {', PARSER + '''pub(super) struct Trial {
    motion219: Option<(usize, usize)>,'''),
    ('        let mode = arg("--duo")?;', '''        let mode = arg("--duo")?;
        let Ok(motion219) = parse_motion219(args, mode) else {
            eprintln!("Duo save error --motion219 requires non-GP nora-photos and 0..629 LO-HI (1..32 frames)");
            return None;
        };'''),
    ('        eprintln!("Duo start mode={mode} run={label} legs={}", order.len());\n        Some(Self {',
     '''        if motion219.is_some() {
            if let Err(e) = fs::create_dir(path.join("Motion")) {
                eprintln!("Duo save error Motion directory: {e}");
                return None;
            }
        }
        eprintln!("Duo start mode={mode} run={label} legs={}", order.len());
        Some(Self {
            motion219,'''),
    ('    fn capture(&self) -> bool {', INDEX + '    fn capture(&self) -> bool {'),
    ('        if self.capture() {', '''        // Only the readback gate expands. capture() still defines shot and GP identity.
        if self.capture() || (!self.interrupted && self.motion_index219(self.frames.len()).is_some()) {'''),
    ('        let dest = if self.nora.is_some() {', '''        // observe has appended the committed row. Reuse its one readback.
        let motion = self.frames.len().checked_sub(1).and_then(|frame| self.motion_index219(frame));
        let motion_path = |i: usize| dir.join("Motion").join(format!("frame-{i:04}.png"));
        let dest = if let Some(i) = motion.filter(|i| !nora::PHOTOS.contains(i)) {
            motion_path(i)
        } else if self.nora.is_some() {'''),
    ('''        let mut png = png::Encoder::new(
            io::BufWriter::new(fs::File::create(&dest)?),''', '''        let mut buffer219 = io::BufWriter::new(fs::File::create(&dest)?);
        let mut png = png::Encoder::new(
            &mut buffer219,'''),
    ('        writer.finish()?;', '''        writer.finish()?;
        if self.motion219.is_some() { buffer219.flush()?; }
        drop(buffer219);
        if let Some(i) = motion.filter(|i| nora::PHOTOS.contains(i)) {
            // The numbered PNG is final. Copy encoded bytes, never the texture again.
            fs::copy(&dest, motion_path(i))?;
        }'''),
)


def transform(src, undo=False):
    for anchor in ('    pub(super) fn committed219(&mut self) {',
                   'let (serial, shot) = (self.frames.len()+1, self.capture());',
                   'dir.join(format!("Nora-{:02}.png",self.id))',
                   'pub fn diagnostic_finished(&mut self, cmd: &CommandBufferRef) {\n        cmd.wait_until_completed();'):
        if src.count(anchor) != 1:
            raise ValueError('Expected I2 trial: ' + anchor[:65])
    if not undo and 'motion219' in src:
        raise ValueError('Motion patch already installed or conflicting')
    for old, new in (reversed(EDITS) if undo else EDITS):
        if undo:
            old, new = new, old
        if src.count(old) != 1:
            raise ValueError('Motion anchor drift: ' + old[:65])
        src = src.replace(old, new)
    return src


def _change(root, undo):
    root = Path(root).absolute()
    dest = root / TRIAL
    if (D/'work' not in root.parents or root.relative_to(D/'work').parts[0].casefold() in ('app','mix-dry222a','dry222a') or '..' in root.parts or root.resolve(strict=True) != root
            or dest.resolve(strict=True) != dest or not dest.is_file() or dest.stat().st_nlink != 1):
        raise ValueError('Motion requires a private, unlinked trial.rs inside D/work')
    old = dest.read_bytes().decode()
    new = transform(old, undo)
    if transform(new, not undo) != old:
        raise ValueError('Motion cannot be reversed cleanly')
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(new.encode())
            f.close()
            tmp.chmod(dest.stat().st_mode & 0o777)
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
    return [TRIAL]


def apply(root):
    return _change(root, False)


def revert(root):
    return _change(root, True)
