//! Content-addressed geometry sidecars. No dependencies outside the Dev build.
use crate::world::{stream, Mesh};
use std::{
    fs::{self, File, OpenOptions},
    io::{self, Read, Write},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicU64, Ordering},
        OnceLock,
    },
};

const INDEX: &[u8; 8] = b"C2IND\0\0\x02";
const HEADER: usize = 8 + 32 + 8 + 32;
// KOVIK005 flushes before the next primitive at one million vertices. Accept
// at most three extra vertices and two triangles per four source vertices.
const MAX_V: usize = 1_000_003;
const MAX_I: usize = MAX_V * 3 / 2;
const MAX_T: usize = 65_536;

fn supported(mode: &str) -> bool {
    matches!(mode, "d04" | "near" | "plane" | "plane_strict")
}
fn conflict(request: &str, mut active: impl FnMut(&str) -> bool) -> Option<&'static str> {
    // Other layout or ordering experiments have their own ID domains.
    // Do not silently replace what they are measuring.
    for key in [
        "SKY261_C4",
        "SKY261_C4_IO",
        "SKY261_C5",
        "SKY261_C6",
        "SKY261_C6_PAGE",
        "SKY261_C6_KEY",
        "SKY261_C6_B6",
    ] {
        if active(key) {
            return Some(key);
        }
    }
    if request == "full" {
        for key in [
            "SKY261_A",
            "SKY261_A2",
            "SKY261_A5",
            "SKY261_A6",
            "SKY261_HOUSE",
            "SKY261_B",
            "SKY261_B6",
            "SKY261_E2",
        ] {
            if active(key) {
                return Some(key);
            }
        }
    }
    None
}
fn directory_for(
    value: Option<&str>,
    request: &str,
    mode: &str,
    path: Option<PathBuf>,
) -> Option<PathBuf> {
    if value != Some(request) || !supported(mode) {
        return None;
    }
    path.filter(|p| p.is_absolute() && p.parent().is_some() && p.is_dir())
}

pub(super) fn directory(request: &str, mode: &str) -> Option<PathBuf> {
    if cfg!(feature = "apple-native") {
        return None;
    }
    let value = std::env::var("SKY261_C2").ok()?;
    if value != request || !supported(mode) || std::env::var("SKY261_C").as_deref() != Ok(mode) {
        return None;
    }
    if let Some(_key) = conflict(request, |k| {
        std::env::var_os(k).is_some_and(|v| !matches!(v.to_str(), Some("" | "0" | "off" | "base")))
    }) {
        #[cfg(all(test, target_os = "macos"))]
        if std::env::var("SKY261_C2_TRACE").as_deref() == Ok("1") {
            eprintln!("C2 {request} {mode} bypass active={_key}");
        }
        return None;
    }
    directory_for(
        Some(&value),
        request,
        mode,
        std::env::var_os("SKY261_C2_DIR").map(Into::into),
    )
}

fn trace(kind: &str, mode: &str, action: &str, path: &Path) {
    #[cfg(all(test, target_os = "macos"))]
    if std::env::var("SKY261_C2_TRACE").as_deref() == Ok("1") {
        eprintln!("C2 {kind} {mode} {action} {}", path.display());
    }
    let _ = (kind, mode, action, path);
}

type Digest = [u8; 32];
// macOS CommonCrypto CommonDigest.h. One shot, at most one district buffer.
// We never hash images. The inputs here are application code and mesh records.
#[link(name = "System")]
unsafe extern "C" {
    fn CC_SHA256(data: *const u8, len: u32, md: *mut u8) -> *mut u8;
}
fn digest(data: &[u8]) -> Digest {
    let n = u32::try_from(data.len()).expect("C2 bounded geometry block");
    let mut out = [0; 32];
    // SAFETY: data spans n initialized bytes, out is a separate writeable
    // SHA-256 digest and the synchronous call retains neither pointer.
    let ptr = unsafe { CC_SHA256(data.as_ptr(), n, out.as_mut_ptr()) };
    debug_assert_eq!(ptr, out.as_mut_ptr());
    out
}
fn stamp(parts: &[&[u8]]) -> Digest {
    let mut data = Vec::with_capacity(parts.len() * 32);
    for p in parts {
        data.extend(digest(p));
    }
    digest(&data)
}
fn hex(d: Digest) -> String {
    use std::fmt::Write;
    let mut s = String::with_capacity(64);
    for b in d {
        let _ = write!(s, "{b:02x}");
    }
    s
}
fn revision() -> &'static Digest {
    static STAMP: OnceLock<Digest> = OnceLock::new();
    STAMP.get_or_init(|| {
        stamp(&[
            include_bytes!("city261.rs"),
            include_bytes!("city261_core.rs"),
            include_bytes!("cache261.rs"),
            include_bytes!("cache261_store.rs"),
            include_bytes!("../world/survey.rs"),
            include_bytes!("../world/stream.rs"),
            std::env::consts::ARCH.as_bytes(),
            &[cfg!(test) as u8, cfg!(debug_assertions) as u8],
        ])
    })
}

pub(super) fn input(m: &Mesh, packed: &[[u32; 6]], mode: &str) -> Option<Digest> {
    if !supported(mode)
        || packed.len() != m.vertices.len()
        || !(1..=MAX_V).contains(&m.vertices.len())
        || !(3..=MAX_I).contains(&m.indices.len())
        || m.indices.len() % 3 != 0
        || !m.tiles.is_empty()
        || !(1..=MAX_T).contains(&m.scenery.len())
    {
        return None;
    }
    let mut meta = Vec::new();
    meta.try_reserve_exact(4 + 9 * m.scenery.len()).ok()?;
    meta.extend([m.cut, m.glass_start, m.casters.start, m.casters.end]);
    for t in &m.scenery {
        meta.extend(t.center.to_array().map(f32::to_bits));
        meta.extend([
            t.radius.to_bits(),
            t.reach.to_bits(),
            t.far.start,
            t.far.end,
        ]);
        meta.extend([t.id as u32, ((t.id as u64) >> 32) as u32]);
    }
    Some(stamp(&[
        INDEX,
        revision(),
        mode.as_bytes(),
        bytemuck::cast_slice(packed),
        bytemuck::cast_slice(&m.indices),
        bytemuck::cast_slice(&meta),
    ]))
}

// Check the actual draw stream, even after a successful file integrity check.
// Identity indices need only a bounds check. Changed ones must encode the
// same 24-byte GPU input, including signed zeros. Metal reserves 0xffff.
fn valid(m: &Mesh, packed: &[[u32; 6]], ix: &[u32]) -> bool {
    let count = m.vertices.len();
    let bound = if stream::small_indices(m) {
        count.min(65535)
    } else {
        count
    };
    ix.len() == m.indices.len()
        && ix.iter().zip(&m.indices).all(|(&new, &old)| {
            if new as usize >= bound || old as usize >= count {
                return false;
            }
            if new == old {
                return true;
            }
            packed[old as usize] == packed[new as usize]
        })
}

fn open(path: &Path) -> io::Result<File> {
    require(path.symlink_metadata()?.is_file())?;
    let file = File::open(path)?;
    require(file.metadata()?.is_file())?;
    Ok(file)
}
fn require(ok: bool) -> io::Result<()> {
    if ok {
        Ok(())
    } else {
        Err(io::ErrorKind::InvalidData.into())
    }
}
fn header(key: Digest, payload: &[u8]) -> [u8; HEADER] {
    let mut data = [0; HEADER];
    data[..8].copy_from_slice(INDEX);
    data[8..40].copy_from_slice(&key);
    data[40..48].copy_from_slice(&(payload.len() as u64).to_le_bytes());
    data[48..].copy_from_slice(&stamp(&[INDEX, &key, payload]));
    data
}
fn read_indices(path: &Path, key: Digest, m: &Mesh, packed: &[[u32; 6]]) -> io::Result<Vec<u32>> {
    let mut file = open(path)?;
    let bytes = m.indices.len() * 4;
    require(file.metadata()?.len() == (HEADER + bytes) as u64)?;
    let mut head = [0; HEADER];
    file.read_exact(&mut head)?;
    require(
        &head[..8] == INDEX && head[8..40] == key && head[40..48] == (bytes as u64).to_le_bytes(),
    )?;
    // Only allocate from the live source count, never from file data.
    let mut ix = Vec::new();
    ix.try_reserve_exact(m.indices.len())
        .map_err(|_| io::ErrorKind::OutOfMemory)?;
    ix.resize(m.indices.len(), 0u32);
    file.read_exact(bytemuck::cast_slice_mut(&mut ix))?;
    require(file.read(&mut [0])? == 0 && head == header(key, bytemuck::cast_slice(&ix)))?;
    require(valid(m, packed, &ix))?;
    Ok(ix)
}

// Each writer owns an exclusive temporary sibling. A failed write cannot
// replace a good result. Older input versions have different destinations.
fn publish(path: &Path, write: impl FnOnce(&mut File) -> io::Result<()>) -> io::Result<()> {
    static NEXT: AtomicU64 = AtomicU64::new(0);
    if let Ok(meta) = path.symlink_metadata() {
        require(meta.is_file())?;
    }
    let tmp = path.with_extension(format!(
        "part-{}-{}",
        std::process::id(),
        NEXT.fetch_add(1, Ordering::Relaxed)
    ));
    let mut file = OpenOptions::new().write(true).create_new(true).open(&tmp)?;
    let result = write(&mut file).and_then(|()| file.flush());
    drop(file);
    let result = result.and_then(|()| fs::rename(&tmp, path));
    if result.is_err() {
        // Only this writer's own unpublished temporary file.
        let _ = fs::remove_file(tmp);
    }
    result
}

pub(super) fn indices_checked(
    dir: &Path,
    m: &Mesh,
    packed: &[[u32; 6]],
    mode: &str,
    key: Digest,
    local: impl FnOnce() -> Option<Vec<u32>>,
) -> Option<Vec<u32>> {
    let path = dir.join(format!("c2-index-v2-{mode}-{}.idx", hex(key)));
    if let Ok(ix) = read_indices(&path, key, m, packed) {
        trace("index", mode, "hit", &path);
        return Some(ix);
    }
    let ix = local()?;
    if !valid(m, packed, &ix) {
        trace("index", mode, "invalid-source", &path);
        return None;
    }
    let bytes = bytemuck::cast_slice(&ix);
    let written = publish(&path, |f| {
        f.write_all(&header(key, bytes))?;
        f.write_all(bytes)
    });
    trace(
        "index",
        mode,
        if written.is_ok() {
            "rebuilt"
        } else {
            "uncached"
        },
        &path,
    );
    Some(ix)
}

#[path = "cache261_full.rs"]
pub(super) mod full;
