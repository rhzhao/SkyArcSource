//! A1 static geometry is encoded once on the build Mac. The executable
//! carries the expected identifiers, never a user-editable override.
use super::{
    loader::{self, Digest},
    Mesh,
};
use crate::apple::{pipeline::ModuleError, render};
use metal::{Buffer, DeviceRef};
use serde::{Deserialize, Serialize};
use std::{collections::BTreeMap, fs::File, io::Read, path::PathBuf};
type Result<T> = std::result::Result<T, String>;
const CHUNK: usize = 1 << 20;
const LZ4: i32 = 0x100;
pub(super) const GENERATION: &str = env!("SKYARC_A1_GENERATION");

// Independent of the encoder. Each owner is an eleven-district stream.
// The original page indices and the output capacity have the same extent
// but belong to different allocations. Neither is the packed word stream.
pub(super) struct Budget {
    pub(super) owner: usize,
    pub(super) vertices: usize,
    pub(super) words: usize,
    pub(super) leaf: usize,
    pub(super) clusters: usize,
    pub(super) groups: usize,
}
pub(super) const BUDGETS: [Budget; 2] = [
    Budget {
        owner: 1,
        vertices: 102_148_512,
        words: 48_395_592,
        leaf: 43_556_436,
        clusters: 77_889,
        groups: 3_397,
    },
    Budget {
        owner: 12,
        vertices: 127_136_832,
        words: 63_788_832,
        leaf: 56_838_444,
        clusters: 73_513,
        groups: 4_450,
    },
];
#[link(name = "compression")]
extern "C" {
    #[cfg(all(feature = "a1-bake", target_os = "macos"))]
    fn compression_encode_buffer(
        dst: *mut u8,
        n: usize,
        src: *const u8,
        len: usize,
        scratch: *mut std::ffi::c_void,
        algorithm: i32,
    ) -> usize;
    fn compression_decode_buffer(
        dst: *mut u8,
        n: usize,
        src: *const u8,
        len: usize,
        scratch: *mut std::ffi::c_void,
        algorithm: i32,
    ) -> usize;
}
#[derive(Serialize, Deserialize)]
struct Part {
    size: usize,
    bytes: usize,
    digest: Digest,
}
#[derive(Serialize, Deserialize)]
struct Index {
    generation: String,
    sources: BTreeMap<usize, Digest>,
    parts: BTreeMap<String, Part>,
}
impl Index {
    fn validate(&self) -> Result<()> {
        if self.generation != GENERATION
            || self.sources.len() != 24
            || self.parts.len() != 34
            || !(0..=22).chain([99]).all(|i| self.sources.contains_key(&i))
            || !(1..=22).all(|i| self.parts.contains_key(&format!("i{i}")))
            || !["v", "records", "rules", "words", "receipts"]
                .iter()
                .all(|k| {
                    [1, 12]
                        .iter()
                        .all(|i| self.parts.contains_key(&format!("{k}{i}")))
                })
            || !["rim", "glass"].iter().all(|k| self.parts.contains_key(*k))
            || !self.parts.values().all(|p| {
                p.size > 0
                    && p.size <= (256 << 20)
                    && p.bytes >= 5 * p.size.div_ceil(CHUNK)
                    && p.bytes <= p.size + 4 * p.size.div_ceil(CHUNK)
            })
        {
            return Err("incomplete A1 geometry generation".into());
        }
        for b in &BUDGETS {
            for (part, size) in [
                ("v", b.vertices),
                ("words", b.words),
                ("records", b.clusters * 32),
                ("receipts", (b.clusters + 1) * 20),
                ("rules", b.groups * 20),
            ] {
                let key = format!("{part}{}", b.owner);
                if self.parts[&key].size != size {
                    return Err(format!("r57guard mismatched Pack table {key}"));
                }
            }
            let mut original = 0;
            for id in b.owner..b.owner + 11 {
                let bytes = self.parts[&format!("i{id}")].size;
                if bytes % 12 != 0 {
                    return Err(format!("r57guard misaligned original page {id}"));
                }
                original += bytes;
            }
            if original != b.leaf {
                return Err(format!("r57guard incomplete original owner {}", b.owner));
            }
        }
        Ok(())
    }
}
fn io(e: std::io::Error) -> String {
    e.to_string()
}

#[cfg(all(feature = "a1-bake", target_os = "macos"))]
pub(super) struct Writer {
    dir: PathBuf,
    index: Index,
}
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
impl Writer {
    pub(super) fn new(dst: &std::path::Path) -> Result<Self> {
        std::fs::create_dir(dst).map_err(io)?;
        Ok(Self {
            dir: dst.to_owned(),
            index: Index {
                generation: GENERATION.into(),
                sources: BTreeMap::new(),
                parts: BTreeMap::new(),
            },
        })
    }
    pub(super) fn source(&mut self, id: usize, m: &Mesh) -> Result<()> {
        if self
            .index
            .sources
            .insert(id, loader::source(id, m)?)
            .is_some()
        {
            return Err("duplicate page".into());
        }
        Ok(())
    }
    pub(super) fn put(&mut self, name: &str, src: &[u8]) -> Result<()> {
        use std::io::Write;
        if self.index.parts.contains_key(name) || src.is_empty() {
            return Err(format!("empty or repeated {name}"));
        }
        let mut f = File::create_new(self.dir.join(format!("{name}.bin"))).map_err(io)?;
        let mut block = vec![0; CHUNK];
        for c in src.chunks(CHUNK) {
            // A record of exactly the destination size denotes a raw block.
            let n = unsafe {
                compression_encode_buffer(
                    block.as_mut_ptr(),
                    c.len(),
                    c.as_ptr(),
                    c.len(),
                    std::ptr::null_mut(),
                    LZ4,
                )
            };
            let data = if n > 0 && n < c.len() { &block[..n] } else { c };
            f.write_all(&(data.len() as u32).to_le_bytes())
                .map_err(io)?;
            f.write_all(data).map_err(io)?;
        }
        f.sync_all().map_err(io)?;
        let bytes = f.metadata().map_err(io)?.len() as usize;
        let part = Part {
            size: src.len(),
            bytes,
            digest: loader::digest(src)?,
        };
        // Independent reread, decompression and geometry identity check.
        let mut check = vec![0; part.size];
        part.decode(
            File::open(self.dir.join(format!("{name}.bin"))).map_err(io)?,
            &mut check,
        )?;
        eprintln!("A1 static {name}: {} -> {bytes} bytes", src.len());
        self.index.parts.insert(name.into(), part);
        Ok(())
    }
    pub(super) fn finish(self) -> Result<()> {
        self.index.validate()?;
        let json = serde_json::to_vec(&self.index).map_err(|e| e.to_string())?;
        std::fs::write(self.dir.join("index.json"), json).map_err(io)
    }
}
impl Part {
    fn decode(&self, mut f: File, out: &mut [u8]) -> Result<()> {
        if f.metadata().map_err(io)?.len() != self.bytes as u64 || out.len() != self.size {
            return Err("static file extent".into());
        }
        let mut block = vec![0u8; CHUNK];
        for c in out.chunks_mut(CHUNK) {
            let mut size = [0; 4];
            f.read_exact(&mut size).map_err(io)?;
            let n = u32::from_le_bytes(size) as usize;
            if n == 0 || n > c.len() {
                return Err("invalid static block size".into());
            }
            if n == c.len() {
                f.read_exact(c).map_err(io)?;
                continue;
            }
            f.read_exact(&mut block[..n]).map_err(io)?;
            // The destination is a fresh, unpublished buffer of the exact extent.
            let got = unsafe {
                compression_decode_buffer(
                    c.as_mut_ptr(),
                    c.len(),
                    block.as_ptr(),
                    n,
                    std::ptr::null_mut(),
                    LZ4,
                )
            };
            if got != c.len() {
                return Err("invalid static block".into());
            }
        }
        if f.read(&mut [0]).map_err(io)? != 0 || loader::digest(out)? != self.digest {
            return Err("stale or truncated A1 geometry".into());
        }
        Ok(())
    }
}

pub(super) struct Reader {
    index: Index,
    dir: PathBuf,
}
impl Reader {
    pub(super) fn open() -> Result<Self> {
        let exe = std::env::current_exe().map_err(io)?;
        let base = exe.parent().ok_or("missing bundle")?;
        let dir = if cfg!(target_os = "ios") {
            base.join(env!("SKYARC_A1_ASSET_DIR"))
        } else {
            base.join("../Resources").join(env!("SKYARC_A1_ASSET_DIR"))
        };
        #[cfg(all(test, target_os = "macos"))]
        let dir = std::env::var_os("SKYARC_A1_PACK")
            .map(PathBuf::from)
            .unwrap_or(dir);
        if !std::fs::symlink_metadata(&dir).map_err(io)?.is_dir() {
            return Err("K22 invalid Pack directory".into());
        }
        let pinned = include_bytes!(concat!(env!("OUT_DIR"), "/arc296k22.json"));
        let index: Index = serde_json::from_slice(pinned).map_err(|e| e.to_string())?;
        index.validate()?;
        // K22 preflight, before any district upload. Open/decode still checks
        // the actual file length and content against the pinned digest.
        for (key, part) in &index.parts {
            let meta = std::fs::symlink_metadata(dir.join(format!("{key}.bin")))
                .map_err(|e| format!("missing Pack part {key}: {e}"))?;
            if !meta.is_file() || meta.len() != part.bytes as u64 {
                return Err(format!("wrong Pack extent {key}"));
            }
        }
        Ok(Self { index, dir })
    }
    pub(super) fn verify(&self, id: usize, m: &Mesh) -> Result<()> {
        if self.index.sources.get(&id) != Some(&loader::source(id, m)?) {
            return Err(format!("unexpected live source {id}"));
        }
        Ok(())
    }
    fn part(&self, name: &str) -> Result<(&Part, File)> {
        Ok((
            self.index.parts.get(name).ok_or("missing static part")?,
            File::open(self.dir.join(format!("{name}.bin"))).map_err(|e| format!("{name}: {e}"))?,
        ))
    }
    pub(super) fn read(&self, name: &str) -> Result<Vec<u8>> {
        let (part, file) = self.part(name)?;
        let mut bytes = vec![0; part.size];
        part.decode(file, &mut bytes)?;
        Ok(bytes)
    }
    pub(super) fn buffer(
        &self,
        d: &DeviceRef,
        name: &str,
    ) -> std::result::Result<Buffer, ModuleError> {
        let (part, file) = self.part(name).map_err(ModuleError::Reject)?;
        if part.size as u64 > d.max_buffer_length() {
            return Err(ModuleError::Reject(format!(
                "static {name} exceeds device budget"
            )));
        }
        let buf = render::shared(d, part.size as u64)?;
        let data = buf.contents().cast::<u8>();
        if data.is_null() || buf.length() != part.size as u64 {
            return Err("unmapped static buffer".into());
        }
        // Sole owner, CPU accessible shared storage; not submitted until verified.
        part.decode(file, unsafe {
            std::slice::from_raw_parts_mut(data, part.size)
        })
        .map_err(ModuleError::Reject)?;
        Ok(buf)
    }
}

#[cfg(all(test, target_os = "macos", not(feature = "a1-bake")))]
#[test]
fn k22_rejects_foreign_and_incomplete_index() {
    let pinned = include_bytes!(concat!(env!("OUT_DIR"), "/arc296k22.json"));
    let fresh = || serde_json::from_slice::<Index>(pinned).unwrap();
    fresh().validate().unwrap();
    let mut pack = fresh();
    pack.generation.push_str("/old");
    assert!(pack.validate().is_err());
    let mut pack = fresh();
    pack.sources.remove(&99);
    assert!(pack.validate().is_err());
    let mut pack = fresh();
    let original = pack.parts.remove("i22").unwrap();
    pack.parts.insert("i23".into(), original);
    assert!(pack.validate().is_err());
    for key in ["v1", "words12", "records1", "rules12", "receipts1", "i22"] {
        let mut pack = fresh();
        pack.parts.get_mut(key).unwrap().size += 12;
        assert!(pack.validate().is_err(), "accepted changed {key}");
    }
}
