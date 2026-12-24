from pathlib import Path
p=Path('v219.rs')
s=p.read_text()
s=s.replace('    mode: String,\n    staged:', '    mode: String,\n    arm: String,\n    staged:')
s=s.replace('if self.staged.len() >= FRAMES {','if self.staged.len() >= FRAMES || row.arm() != self.arm {')
a=s.index('    // The three CSVs')
b=s.index('    fn csv(',a)
s=s[:a]+r'''    fn publish(self) -> io::Result<()> {
        use std::io::Write;
        if self.staged.len() != FRAMES {
            return Err(io::Error::other("V1 incomplete trial"));
        }
        let mut body = Vec::new();
        writeln!(&mut body, "{HEADER}")?;
        for (i, row) in self.staged.iter().enumerate() {
            row.write_row(i + 1, &mut body)?;
        }
        let snapshot = Snapshot { dir: &self.dir, mode: &self.mode, arm: &self.arm };
        snapshot.joined(&body)?;
        publish_new(&self.dir, |file| file.write_all(&body))?;
        // A publication failure never grants permission to pull the directory.
        if snapshot.read("v1.frames.csv")? != body {
            return Err(io::Error::other("V1 publication changed"));
        }
        Ok(())
    }
}

use std::os::unix::fs::MetadataExt;
use std::path::{Component, Path};
const MAX_FILE: u64 = 4 * 1024 * 1024;

fn directory(dir: &Path) -> io::Result<()> {
    if !dir.is_absolute() || dir.components().any(|x| x == Component::ParentDir) {
        return Err(io::Error::other("V1 unsafe path"));
    }
    for p in dir.ancestors() {
        if !p.symlink_metadata()?.is_dir() {
            return Err(io::Error::other("V1 linked directory"));
        }
    }
    Ok(())
}

fn same_file(path: &Path, opened: &std::fs::Metadata) -> io::Result<()> {
    let current = path.symlink_metadata()?;
    if !current.is_file() || current.dev() != opened.dev() || current.ino() != opened.ino() {
        return Err(io::Error::other("V1 evidence replaced"));
    }
    Ok(())
}

fn publish_new(dir: &Path, write: impl FnOnce(&mut std::fs::File) -> io::Result<()>) -> io::Result<()> {
    use std::io::Write;
    directory(dir)?;
    let tmp = dir.join("v1.frames.csv.part");
    let dst = dir.join("v1.frames.csv");
    // A pre-existing file, directory or symlink is never ours to remove.
    let mut file = std::fs::File::create_new(&tmp)?;
    let inode = file.metadata();
    let result = (|| {
        write(&mut file)?;
        file.flush()?;
        file.sync_all()?;
        directory(dir)?;
        same_file(&tmp, inode.as_ref().map_err(|_| io::Error::other("V1 temporary metadata"))?)?;
        std::fs::hard_link(&tmp,&dst)?;
        same_file(&dst, &file.metadata()?)
    })();
    // Catch every ordinary write/flush/sync/link failure and fail closed on
    // cleanup errors. Keep the handle live while checking ownership.
    directory(dir)?;
    same_file(&tmp, &inode.or_else(|_| file.metadata())?)?;
    std::fs::remove_file(tmp)?;
    result
}

struct Snapshot<'a> {
    dir: &'a Path,
    mode: &'a str,
    arm: &'a str,
}
impl Snapshot<'_> {
    fn read(&self, name: &str) -> io::Result<Vec<u8>> {
        use std::io::Read;
        directory(self.dir)?;
        let path = self.dir.join(name);
        let meta = path.symlink_metadata()?;
        if !meta.is_file() || meta.len() > MAX_FILE {
            return Err(io::Error::other("V1 bad evidence file"));
        }
        let file = std::fs::File::open(&path)?;
        let opened = file.metadata()?;
        same_file(&path,&opened)?;
        if opened.dev()!=meta.dev() || opened.ino()!=meta.ino() {
            return Err(io::Error::other("V1 stale file"));
        }
        let mut bytes = Vec::new();
        file.take(MAX_FILE + 1).read_to_end(&mut bytes)?;
        same_file(&path,&opened)?;
        if bytes.len() as u64 != meta.len() {
            return Err(io::Error::other("V1 file changed size"));
        }
        Ok(bytes)
    }
'''+s[b:]
a=s.index('    fn joined(')
b=s.index('        let meta: serde_json::Value',a)
s=s[:a]+r'''    fn joined(&self, body: &[u8]) -> io::Result<()> {
        let arm = self.arm;
        let ledger = std::str::from_utf8(body).map_err(io::Error::other)?;
        let mut lines = ledger.lines();
        if !matches!(self.mode, "nora-stages" | "nora-photos")
            || !matches!(arm, "VS" | "VO") || body.len() as u64 > MAX_FILE
            || !ledger.ends_with('\n') || lines.next()!=Some(HEADER)
            || lines.clone().count()!=FRAMES
        {
            return Err(io::Error::other("V1 invalid final ledger"));
        }
'''+s[b:]
s=s.replace('        let arm = self.staged[0].arm();\n','')
s=s.replace('            || meta["lab"]["actual"] != arm','            || meta["lab"]["partial"] != ""\n            || meta["lab"]["actual"] != arm')
s=s.replace('        let (mut submit, mut start, mut present)', '        let mut generation = None;\n        let (mut submit, mut start, mut present)')
a=s.index('            let c = self.staged[i].counts;')
b=s.index('                || n[1] != f[0]',a)
s=s[:a]+r'''            let v: Vec<_> = lines.next().ok_or_else(bad)?.split(',').collect();
            if r.len() != 16 || f.len() != 37 || n.len() != 22 || v.len() != 15 {
                return Err(bad());
            }
            let count = |s: &str| {
                s.parse::<u64>().ok().filter(|x| x.to_string()==s).ok_or_else(bad)
            };
            let (parents, draws) = (count(v[4])?, count(v[5])?);
            let (total, proposed, tris, removed) =
                (count(v[6])?, count(v[7])?, count(v[8])?, count(v[9])?);
            if v[0] != (i+1).to_string() || v[1] != arm
                || v[2]!="23" || v[3]!="22" || v[14]!="1"
                || v[10..14].iter().any(|h| h.len()!=16 || !h.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
                || v[12]!=v[13] || *generation.get_or_insert(v[10])!=v[10]
                || draws>parents || (parents==0)!=(draws==0) || (total>0 && draws==0)
                || proposed>total || total>tris || proposed>removed || removed>tris
                || total>u64::from(u32::MAX) || proposed>=u64::from(u32::MAX)
                || (total==0)!=(tris==0) || (proposed==0)!=(removed==0)
                || arm=="VS" && proposed!=0
                || r[0] != v[0] || n[0] != v[0]
                || r[1] != arm || r[11] != arm || r[12] != arm || r[15] != "A"
                || r[7..11] != v[6..10]
'''+s[b:]
s=s.replace('''            // Fixed capture''','''            if (number(n[2])? - (i as f64 - 60.) / 30.).abs() > 0.00001 {
                return Err(bad());
            }
            // Fixed capture''')
a=s.index('    fn publish(self)',s.index('    fn joined('))
b=s.index('    let Ok(mut lock) = state.lock()',a)
s=s[:a]+r'''}

// Optional V3 recheck after V1 publication. Both phases use exactly the same
// bounded reader, final row validation and per-file CRCs. I2 owns the rest
// of the image/stage set and the end-to-end package validation.
#[allow(dead_code)]
pub(crate) fn verify_final219(dir: &Path, mode: &str, arm: &str) -> Result<(), String> {
    let snapshot = Snapshot { dir, mode, arm };
    let read = || {
        directory(dir)?;
        for name in ["nora219.json.part", "v1.frames.csv.part", "v3.invalid"] {
            match dir.join(name).symlink_metadata() {
                Err(e) if e.kind() == io::ErrorKind::NotFound => (),
                _ => return Err(io::Error::other("V1 pending or invalid")),
            }
        }
        snapshot.joined(&snapshot.read("v1.frames.csv")?)
    };
    read().map_err(|e| e.to_string())
}

// Close even an empty trial exactly once. A success cannot be manufactured
// by never observing a submission, or by submitting after a failed close.
pub(crate) fn finish() -> bool {
    let state = LOG.get_or_init(|| {
        let args: Vec<_> = std::env::args().collect();
        Mutex::new(match run_label(&args) {
            Ok(None) => Ok(None),
            Ok(Some(_)) => Err("V1 zero submissions".into()),
            Err(e) => Err(e.to_string()),
        })
    });
'''+s[b:]
s=s.replace('''    if !matches!(unique("--duo")?, Some("nora-photos" | "nora-stages")) {
        return Ok(None);
    }''','''    let duo = unique("--duo")?;
    let arm = unique("--experiment219")?;
    let label = unique("--run")?;
    if label.is_some_and(|s| s.is_empty() || s.len()>48 || !s.bytes().all(|c| c.is_ascii_alphanumeric() || c==b'-'))
        || arm==Some("") || duo==Some("") {
        return Err(bad());
    }
    if !matches!(arm,Some("VS" | "VO")) {
        return Ok(None);
    }
    if !matches!(duo.ok_or_else(bad)?, "nora-photos" | "nora-stages") {
        return Ok(None);
    }''')
a=s.index('    let label = unique("--run")?\n')
b=s.index('\n}',a)
s=s[:a]+'''    label.map(Some).ok_or_else(bad)'''+s[b:]
s=s.replace('''    if root.is_symlink() || dir.is_symlink() || !dir.is_dir() {
        return Err(bad());
    }''','''    directory(&dir)?;
    let arm = args.windows(2).find(|a| a[0] == "--experiment219").ok_or_else(bad)?[1].clone();''')
s=s.replace('Ok(Some(Log { dir, mode, staged }))','Ok(Some(Log { dir, mode, arm, staged }))')
p.write_text(s)
