//! Offline diagnostics. Reject stale identities, including replacement of a
//! partial file while publishing. Only the owner can remove its own partial.
use std::io::{self, Read, Write};
use std::os::unix::fs::MetadataExt;
use std::path::Path;

pub(crate) fn directory(dir: &Path) -> io::Result<()> {
    if !dir.is_absolute()
        || dir
            .components()
            .any(|c| c == std::path::Component::ParentDir)
    {
        return Err(io::Error::other("unsafe diagnostic directory"));
    }
    for p in dir.ancestors() {
        if !p.symlink_metadata()?.is_dir() {
            return Err(io::Error::other("linked diagnostic directory"));
        }
    }
    Ok(())
}

fn same(path: &Path, file: &std::fs::Metadata) -> io::Result<()> {
    let current = path.symlink_metadata()?;
    if !current.is_file()
        || current.dev() != file.dev()
        || current.ino() != file.ino()
        || current.len() != file.len()
    {
        return Err(io::Error::other("replaced evidence file"));
    }
    Ok(())
}

pub(crate) fn small(dir: &Path, name: &str) -> io::Result<Vec<u8>> {
    directory(dir)?;
    if !matches!(
        name,
        "flight.csv"
            | "nora.csv"
            | "route218.csv"
            | "nora219.json"
            | "v1.frames.csv"
            | "v3.frames.csv"
    ) {
        return Err(io::Error::other("unexpected ledger name"));
    }
    let path = dir.join(name);
    const MAX: u64 = 4 * 1024 * 1024;
    let metadata = path.symlink_metadata()?;
    if !metadata.is_file() || metadata.len() == 0 || metadata.len() > MAX {
        return Err(io::Error::other("unsafe or oversized ledger"));
    }
    let file = std::fs::File::open(&path)?;
    let opened = file.metadata()?;
    same(&path, &opened)?;
    same(&path, &metadata)?;
    let mut bytes = Vec::new();
    file.take(MAX + 1).read_to_end(&mut bytes)?;
    directory(dir)?;
    same(&path, &opened)?;
    if bytes.len() as u64 != metadata.len() {
        return Err(io::Error::other("ledger changed while reading"));
    }
    Ok(bytes)
}

pub(crate) fn publish(
    dir: &Path,
    write: impl FnOnce(&mut std::fs::File) -> io::Result<()>,
) -> io::Result<()> {
    directory(dir)?;
    let tmp = dir.join("v3.seal.part");
    let dst = dir.join("v3.seal");
    let mut file = std::fs::File::create_new(&tmp)?;
    let result = (|| {
        write(&mut file)?;
        file.flush()?;
        file.sync_all()?;
        directory(dir)?;
        same(&tmp, &file.metadata()?)?;
        for name in ["v3.invalid", "v1.frames.csv.part", "nora219.json.part"] {
            match dir.join(name).symlink_metadata() {
                Err(e) if e.kind() == io::ErrorKind::NotFound => (),
                _ => return Err(io::Error::other("pending or invalid before seal")),
            }
        }
        std::fs::hard_link(&tmp, &dst)?;
        same(&dst, &file.metadata()?)
    })();
    directory(dir)?;
    same(&tmp, &file.metadata()?)?;
    std::fs::remove_file(tmp)?;
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::os::unix::fs::symlink;
    fn fresh(tag: &str) -> std::path::PathBuf {
        let d = std::env::temp_dir().join(format!("v3-{}-{}", std::process::id(), tag));
        fs::create_dir(&d).unwrap();
        d
    }
    #[test]
    fn exclusive() {
        let d = fresh("publish");
        let tmp = d.join("v3.seal.part");
        let dst = d.join("v3.seal");
        let seal = || publish(&d, |f| writeln!(f, "new"));
        fs::write(&tmp, "old").unwrap();
        assert!(seal().is_err());
        assert_eq!(fs::read(&tmp).unwrap(), b"old");
        fs::remove_file(&tmp).unwrap();
        assert!(publish(&d, |f| {
            writeln!(f, "partial")?;
            Err(io::Error::other("injected"))
        })
        .is_err());
        assert!(!tmp.exists() && !dst.exists());
        fs::write(&dst, "previous").unwrap();
        assert!(seal().is_err());
        assert_eq!(fs::read(&dst).unwrap(), b"previous");
        assert!(!tmp.exists());
        fs::remove_file(&dst).unwrap();
        for name in ["v3.invalid", "v1.frames.csv.part", "nora219.json.part"] {
            let path = d.join(name);
            symlink("absent", &path).unwrap();
            assert!(seal().is_err());
            assert!(!tmp.exists() && !dst.exists());
            fs::remove_file(path).unwrap();
        }
        seal().unwrap();
        assert_eq!(fs::read(&dst).unwrap(), b"new\n");
        assert!(!tmp.exists());
    }
    #[test]
    fn replacement() {
        let d = fresh("race");
        let tmp = d.join("v3.seal.part");
        assert!(publish(&d, |file| {
            writeln!(file, "owned")?;
            fs::rename(&tmp, d.join("moved"))?;
            fs::write(&tmp, b"other\n")
        })
        .is_err());
        assert_eq!(fs::read(&tmp).unwrap(), b"other\n");
        assert!(!d.join("v3.seal").exists());
    }
    #[test]
    fn bounded() {
        let d = fresh("read");
        let path = d.join("nora.csv");
        fs::write(&path, "ok").unwrap();
        assert_eq!(small(&d, "nora.csv").unwrap(), b"ok");
        symlink("nora.csv", d.join("flight.csv")).unwrap();
        symlink(&d, d.join("via")).unwrap();
        assert!(small(&d, "flight.csv").is_err());
        assert!(small(&d.join("via"), "nora.csv").is_err());
        assert!(small(&d, "../nora.csv").is_err());
        fs::File::create(&path)
            .unwrap()
            .set_len(4 * 1024 * 1024 + 1)
            .unwrap();
        assert!(small(&d, "nora.csv").is_err());
    }
}
