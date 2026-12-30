//! Disk-only implementation shared by the two flight recorders. The parent owns
//! the exact table version, filename prefix and row ordering of its own schema.
use super::{rank_row, HEADER, SLOTS, SLOT_PREFIX};
use std::{
    fs::{self, File, OpenOptions},
    io::{self, BufRead, BufReader, BufWriter, Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    sync::atomic::{AtomicU64, Ordering},
    time::{SystemTime, UNIX_EPOCH},
};

// Confirm the path still refers to the regular file we opened. In particular,
// never rotate a symlink or a Unix file with another retained name.
fn owns_path(file: &File, path: &Path, links: u64) -> bool {
    let (Ok(current), Ok(named)) = (file.metadata(), path.symlink_metadata()) else {
        return false;
    };
    if !current.is_file() || !named.is_file() {
        return false;
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        current.dev() == named.dev() && current.ino() == named.ino() && current.nlink() == links
    }
    #[cfg(not(unix))]
    {
        let _ = links;
        true
    }
}

fn initialized(path: &Path) -> io::Result<File> {
    let mut file = OpenOptions::new()
        .read(true)
        .write(true)
        .create_new(true)
        .open(path)?;
    file.try_lock().map_err(io::Error::other)?;
    file.write_all(HEADER.as_bytes())?;
    Ok(file)
}

// On APFS publish a fully initialized file with create-if-absent semantics.
// A timestamp alone is not unique between concurrent writers in one process.
pub(super) fn publish_new(path: &Path) -> io::Result<File> {
    static SERIAL: AtomicU64 = AtomicU64::new(0);
    let nonce = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(io::Error::other)?
        .as_nanos();
    let id = SERIAL.fetch_add(1, Ordering::Relaxed);
    let staging = path.with_extension(format!("init-{}-{nonce}-{id}", std::process::id()));
    let file = initialized(&staging)?;
    let linked = fs::hard_link(&staging, path);
    finish_publish(file, &staging, path, linked, |p| fs::remove_file(p))
}

fn finish_publish(
    file: File,
    staging: &Path,
    path: &Path,
    linked: io::Result<()>,
    mut release: impl FnMut(&Path) -> io::Result<()>,
) -> io::Result<File> {
    let links = if linked.is_ok() { 2 } else { 1 };
    for attempt in 0..3 {
        if !owns_path(&file, staging, links) {
            return Err(io::Error::other("cadence staging identity changed"));
        }
        match release(staging) {
            Ok(()) => break,
            Err(_) if attempt < 2 => continue,
            Err(e) => {
                // Roll back only the new, still-locked, header-only alias.
                // Never touch an old slot, a user link or another writer.
                #[cfg(unix)]
                if linked.is_ok()
                    && owns_path(&file, staging, 2)
                    && owns_path(&file, path, 2)
                    && file.metadata()?.len() == HEADER.len() as u64
                {
                    fs::remove_file(path)?;
                }
                return Err(e);
            }
        }
    }
    if let Err(e) = linked {
        if e.kind() == io::ErrorKind::AlreadyExists {
            return Err(e);
        }
        // exFAT and other volumes without hard links. create_new still
        // refuses an occupied name. Never rename over another file.
        return initialized(path);
    }
    if !owns_path(&file, path, 1) {
        return Err(io::Error::other("cadence slot identity changed"));
    }
    Ok(file)
}

// Rank by the first recorded frame's time, then sequence. Filesystem mtime
// can tie for several rotations and does not order retained observations.
fn slot_age(file: &mut File) -> Option<(u128, u64)> {
    let mut check = [0; HEADER.len()];
    file.read_exact(&mut check).ok()?;
    if check != HEADER.as_bytes() {
        return None;
    }
    let mut first = String::new();
    BufReader::new(file.take(2048)).read_line(&mut first).ok()?;
    if first.is_empty() {
        return Some((0, 0));
    }
    rank_row(&first)
}

pub(super) fn open_slot(dir: &Path) -> io::Result<BufWriter<File>> {
    let mut oldest: Option<((u128, u64), File, PathBuf)> = None;
    let mut failure = None;
    for i in 0..SLOTS {
        let path = dir.join(format!("{SLOT_PREFIX}{i}.csv"));
        match path.symlink_metadata() {
            Err(e) if e.kind() == io::ErrorKind::NotFound => match publish_new(&path) {
                Ok(file) => return Ok(BufWriter::with_capacity(64 * 1024, file)),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(e) => {
                    failure = Some(e);
                    continue;
                }
            },
            // A volume without hard links must create before locking.
            // Do not take the creator's lock while its header is incomplete.
            Ok(m) if m.is_file() && m.len() >= HEADER.len() as u64 => {}
            _ => continue,
        }
        let Ok(mut file) = OpenOptions::new().read(true).write(true).open(&path) else {
            continue;
        };
        if file.try_lock().is_err() || !owns_path(&file, &path, 1) {
            continue;
        }
        let Some(age) = slot_age(&mut file) else {
            continue;
        };
        if oldest.as_ref().is_none_or(|(time, _, _)| age < *time) {
            oldest = Some((age, file, path));
        }
    }
    let Some((_, mut file, path)) = oldest else {
        return Err(failure.unwrap_or_else(|| {
            io::Error::new(
                io::ErrorKind::WouldBlock,
                "all cadence slots busy or unrecognized",
            )
        }));
    };
    if !owns_path(&file, &path, 1) {
        return Err(io::Error::other("cadence slot identity changed"));
    }
    reset_payload(&mut file)?;
    Ok(BufWriter::with_capacity(64 * 1024, file))
}

fn reset_payload(file: &mut File) -> io::Result<()> {
    let offset = HEADER.len() as u64;
    file.seek(SeekFrom::Start(offset))?;
    file.set_len(offset)
}

pub(super) fn rotate(dir: &Path, writer: &mut BufWriter<File>) -> io::Result<()> {
    writer.flush()?;
    // Keep the current lease until the replacement is locked. When all
    // other slots are taken, recycle this exact file without an unlock gap.
    match open_slot(dir) {
        Ok(next) => *writer = next,
        Err(e) if e.kind() == io::ErrorKind::WouldBlock => {
            let file = writer.get_mut();
            file.rewind()?;
            if slot_age(file).is_none()
                || !(0..SLOTS)
                    .any(|i| owns_path(file, &dir.join(format!("{SLOT_PREFIX}{i}.csv")), 1))
            {
                return Err(io::Error::other("cadence slot identity changed"));
            }
            reset_payload(file)?;
        }
        Err(e) => return Err(e),
    }
    Ok(())
}
