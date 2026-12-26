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

const INDEX: &[u8; 8] = b"C2IND\0\0\x04";
const HEADER: usize = 8 + 32 + 8 + 32;
// KOVIK005 flushes before the next primitive at one million vertices. Accept
// at most three extra vertices and two triangles per four source vertices.
const MAX_V: usize = 1_000_003;
const MAX_I: usize = MAX_V * 3 / 2;
const MAX_T: usize = 65_536;

fn supported(mode: &str) -> bool {
    matches!(mode, "d04" | "near" | "plane" | "plane_strict")
}
fn conflict(request: &str, mut read: impl FnMut(&str) -> Option<String>) -> Option<&'static str> {
    // Match C1/r5, C4/r4 and C5/r5 on cross-route disabled values. Actual
    // algorithm names retain the case and whitespace rules of their owner.
    let active = |s: Option<String>| {
        s.filter(|v| {
            !matches!(
                v.trim().to_ascii_lowercase().as_str(),
                "" | "0" | "off" | "base" | "false" | "none"
            )
        })
    };
    // C4/r4 accepts precisely these eight modes. A typo is not a layout.
    if matches!(
        read("SKY261_C4").as_deref(),
        Some(
            "auto"
                | "local"
                | "corner"
                | "decode"
                | "decode_corner"
                | "decode_local"
                | "decode_tile"
                | "decode_plane"
        )
    ) {
        return Some("SKY261_C4");
    }
    for key in [
        "SKY261_C1_IO",
        "SKY261_C4_IO",
        "SKY261_C5",
        "SKY261_C6",
        "SKY261_C6_KEY",
        "SKY261_C6_B6",
        "SKY261_B6",
        "SKY261_A6R",
        "SKY261_A6R2",
        "SKY261_A6R3",
        "SKY261_A6R4",
        "SKY261_A6R5",
        "SKY261_A6R6",
        "SKY261_A6R7",
        "SKY261_A6R8",
        "SKY261_A6R9",
    ] {
        if active(read(key)).is_some() {
            return Some(key);
        }
    }
    if let Some(page) = active(read("SKY261_C6_PAGE")) {
        // These two run on the returned C1 stream and current tile ranges.
        // Neither output nor any result of the reordering is cached.
        if request != "index" || !matches!(page.as_str(), "order" | "keep") {
            return Some("SKY261_C6_PAGE");
        }
    }
    if std::env::vars_os().any(|(name, value)| {
        let Some(suffix) = name.to_str().and_then(|key| key.strip_prefix("SKY261_A6R")) else {
            return false;
        };
        suffix.bytes().all(|b| b.is_ascii_digit())
            && active(Some(value.to_string_lossy().into_owned())).is_some()
    }) {
        return Some("SKY261_A6R*");
    }
    if request == "full" {
        if active(read("SKY261_B")).is_some() {
            if read("SKY261_B_BASE").as_deref() != Some("only") {
                return Some("SKY261_B");
            }
            // An aggregated B draw is not the reviewed, slot-only B1/r2 case.
            if active(read("SKY261_B_BATCH")).is_some_and(|v| v != "1") {
                return Some("SKY261_B_BATCH");
            }
        }
        for key in [
            "SKY261_A",
            "SKY261_A1",
            "SKY261_A2",
            "SKY261_A3",
            "SKY261_A3T",
            "SKY261_A4",
            "SKY261_A5",
            "SKY261_A6",
            "SKY261_HOUSE",
            "SKY261_WINDOW",
            "SKY261_B5",
            "SKY261_D",
            "SKY261_D1",
            "SKY261_D2",
            "SKY261_D2_PACK",
            "SKY261_D3",
            "SKY261_E",
            "SKY261_E1",
            "SKY261_E2",
            "SKY261_E3",
            "SKY261_F",
            "SKY261_F1",
            "SKY261_F2",
        ] {
            if active(read(key)).is_some() {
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
        std::env::var_os(k).map(|v| v.to_string_lossy().into_owned())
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
    // C1 local_indices receives only packed, indices and mode.
    // Keep live source eligibility and per-corner safety checks, but a
    // different camera reach, culling sphere or split cannot change C1.
    Some(stamp(&[
        INDEX,
        revision(),
        mode.as_bytes(),
        bytemuck::cast_slice(packed),
        bytemuck::cast_slice(&m.indices),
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
    let path = dir.join(format!("c2-index-v4-{mode}-{}.idx", hex(key)));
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
