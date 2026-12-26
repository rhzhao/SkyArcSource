//! Optional startup experiment. Prepare a layer from the original KOVIK005
//! decoder or load it in checked chunks into mapped buffers. Metadata is
//! replayed only after all of a layer has succeeded. No device objects on disk.
use super::super::super::{city261, w, Geometry};
use super::{
    directory, hex, open, publish, require, revision, stamp, trace, Digest, MAX_I, MAX_T, MAX_V,
};
use crate::world::{
    kovik::{self, C2Tail},
    stream,
    survey::{FacadeVertex, MirrorFlags},
    Mesh, Tile,
};
use std::{
    fs::File,
    io::{self, Read, Write},
    path::Path,
};

const MAGIC: &[u8; 8] = b"C2FUL\0\0\x04";
const BLOCK: usize = 256 * 1024;
const MAX_META: usize = 131072;
const _: () = assert!(size_of::<FacadeVertex>() == 24 && cfg!(target_endian = "little"));

include!("cache261_contract.rs");
// Verify the exact installed file before applying the preflight proof.
// A later source edit always takes its own content key.
fn decoder_version(src: &[u8]) -> Digest {
    let actual = super::digest(src);
    if actual == C2_INSTALLED {
        C2_LEVEL_ZERO
    } else {
        actual
    }
}
fn production_source(src: &str) -> &[u8] {
    // The optional test-only verifier below never feeds a cache payload.
    src.split_once("\n// C2_OFFLINE_VERIFIER\n")
        .map_or(src, |(body, _)| body)
        .as_bytes()
}
struct Source<'a> {
    bytes: &'a [u8],
    key: Digest,
    count: [u32; 2],
    mode: &'a str,
}
impl<'a> Source<'a> {
    fn new(bytes: &'a [u8], id: u32, mode: &'a str) -> io::Result<Self> {
        // Authoritative counts come from the live compressed layer, never
        // from a cached file. Only inflate its first 20 bytes on a hit.
        require(super::supported(mode) && bytes.len() <= u32::MAX as usize)?;
        let mut head = [0u8; 20];
        flate2::read::ZlibDecoder::new(bytes).read_exact(&mut head)?;
        require(&head[..8] == b"KOVIK005")?;
        let [faces, nv, ni]: [u32; 3] = bytemuck::pod_read_unaligned(&head[8..]);
        require(
            faces > 0
                && faces <= 16_000_000
                && nv >= faces * 3
                && nv <= faces * 4
                && ni == (nv - 2 * faces) * 3,
        )?;
        let key = stamp(&[
            MAGIC,
            revision(),
            production_source(include_str!("cache261_full.rs")),
            &decoder_version(include_bytes!("../world/kovik.rs")),
            include_bytes!("../world.rs"),
            mode.as_bytes(),
            &id.to_le_bytes(),
            bytes,
        ]);
        Ok(Self {
            bytes,
            key,
            count: [nv, ni],
            mode,
        })
    }
}

// Each chunk is bound to the complete source revision and its ordinal. File
// data never decides how many bytes are safe to allocate without bounds.
struct Chunks<'a> {
    file: &'a mut File,
    key: Digest,
    next: u32,
    scratch: Vec<u8>,
}
impl<'a> Chunks<'a> {
    fn new(file: &'a mut File, key: Digest) -> Self {
        Self {
            file,
            key,
            next: 0,
            scratch: Vec::new(),
        }
    }
    fn write(&mut self, bytes: &[u8]) -> io::Result<()> {
        for b in bytes.chunks(BLOCK) {
            self.file
                .write_all(&stamp(&[&self.key, &self.next.to_le_bytes(), b]))?;
            self.file.write_all(b)?;
            self.next += 1;
        }
        Ok(())
    }
    fn scan(
        &mut self,
        mut left: usize,
        check: impl Fn(&[u8]) -> bool,
        mut consume: impl FnMut(&[u8]),
    ) -> io::Result<()> {
        // The writer never needs a scratch page. The reader allocates
        // one bounded block per layer, including the offline verifier.
        if self.scratch.is_empty() && left > 0 {
            self.scratch
                .try_reserve_exact(BLOCK)
                .map_err(|_| io::ErrorKind::OutOfMemory)?;
            self.scratch.resize(BLOCK, 0);
        }
        while left != 0 {
            let mut seal = [0u8; 32];
            self.file.read_exact(&mut seal)?;
            let tmp = &mut self.scratch[..left.min(BLOCK)];
            self.file.read_exact(tmp)?;
            require(seal == stamp(&[&self.key, &self.next.to_le_bytes(), tmp]) && check(tmp))?;
            consume(tmp);
            left -= tmp.len();
            self.next += 1;
        }
        Ok(())
    }
    fn read(&mut self, bytes: &mut [u8], check: impl Fn(&[u8]) -> bool) -> io::Result<()> {
        let mut at = 0;
        self.scan(bytes.len(), check, |part| {
            bytes[at..at + part.len()].copy_from_slice(part);
            at += part.len();
        })
    }
    fn raw<T: bytemuck::Pod + Default>(&mut self, n: usize) -> io::Result<Vec<T>> {
        let mut values = Vec::new();
        values
            .try_reserve_exact(n)
            .map_err(|_| io::ErrorKind::OutOfMemory)?;
        values.resize(n, T::default());
        self.read(bytemuck::cast_slice_mut(&mut values), |_| true)?;
        Ok(values)
    }
    fn fixed<const N: usize>(&mut self) -> io::Result<[u32; N]> {
        let mut v = [0u32; N];
        self.read(bytemuck::cast_slice_mut(&mut v), |_| true)?;
        Ok(v)
    }
}

trait Upload {
    type Buffer;
    fn copy(&self, vertex: bool, bytes: &[u8]) -> io::Result<Self::Buffer>;
    fn take(
        &self,
        vertex: bool,
        size: usize,
        c: &mut Chunks,
        check: impl Fn(&[u8]) -> bool,
    ) -> io::Result<Self::Buffer>;
}
impl Upload for w::Device {
    type Buffer = w::Buffer;
    fn copy(&self, vertex: bool, bytes: &[u8]) -> io::Result<Self::Buffer> {
        mapped(self, vertex, bytes.len(), |dst| {
            dst.copy_from_slice(bytes);
            Ok(())
        })
    }
    fn take(
        &self,
        vertex: bool,
        size: usize,
        c: &mut Chunks,
        check: impl Fn(&[u8]) -> bool,
    ) -> io::Result<Self::Buffer> {
        mapped(self, vertex, size, |out| c.read(out, check))
    }
}
fn mapped(
    d: &w::Device,
    vertex: bool,
    size: usize,
    copy: impl FnOnce(&mut [u8]) -> io::Result<()>,
) -> io::Result<w::Buffer> {
    let n = (size as u64).next_multiple_of(w::COPY_BUFFER_ALIGNMENT);
    require(n > 0 && n <= d.limits().max_buffer_size)?;
    let buffer = d.create_buffer(&w::BufferDescriptor {
        label: Some(if vertex { "C2 Facade" } else { "C2 indices" }),
        size: n,
        usage: if vertex {
            w::BufferUsages::VERTEX
        } else {
            w::BufferUsages::INDEX
        },
        mapped_at_creation: true,
    });
    let result = {
        let mut mapped = buffer.slice(..).get_mapped_range_mut();
        let (payload, pad) = mapped.as_mut().split_at_mut(size);
        pad.fill(0);
        copy(payload)
    };
    buffer.unmap();
    result?;
    Ok(buffer)
}

struct Page<B> {
    v: B,
    i: B,
    len: u32,
    small: bool,
    scenery: Vec<Tile>,
    dry: Box<[bool]>,
}
impl Page<w::Buffer> {
    fn geometry(self) -> Geometry {
        let format = if self.small {
            w::IndexFormat::Uint16
        } else {
            w::IndexFormat::Uint32
        };
        Geometry::page_with_buffers(self.v, self.i, format, self.len, self.scenery, self.dry)
    }
}
struct Layer<B> {
    pages: Vec<Page<B>>,
    tail: C2Tail,
}

// Mirror stream::small_indices. At exactly 65,536 vertices the draw
// stream decides the width. The reader also checks the reserved u16 ID.
fn shape(rem: &mut [u32; 2], [nv, ni, nt, width]: [u32; 4]) -> io::Result<()> {
    require(
        (3..=MAX_V as u32).contains(&nv)
            && (3..=MAX_I as u32).contains(&ni)
            && (1..=MAX_T as u32).contains(&nt)
            && ni % 3 == 0
            && ni >= nv
            && 2 * ni <= 3 * nv
            && nv <= rem[0]
            && ni <= rem[1]
            && (nv == rem[0] || nv >= 1_000_000)
            && ((nv <= 65536 && width == 2) || (nv >= 65536 && width == 4)),
    )?;
    rem[0] -= nv;
    rem[1] -= ni;
    require((rem[0] == 0) == (rem[1] == 0))
}
fn tiles(rows: &[[u32; 9]], len: u32) -> io::Result<(Vec<Tile>, Box<[bool]>)> {
    let mut last = 0;
    let (mut scenery, mut flags) = (
        Vec::with_capacity(rows.len()),
        Vec::with_capacity(rows.len()),
    );
    for &[x, y, z, r, h, id, a, b, dry] in rows {
        let [x, y, z, radius, reach] = [x, y, z, r, h].map(f32::from_bits);
        let center = glam::Vec3::new(x, y, z);
        require(
            id as usize == scenery.len()
                && center.is_finite()
                && radius.is_finite()
                && radius >= 0.
                && reach > 0.
                && a == last
                && a < b
                && b % 3 == 0
                && b <= len
                && dry <= 1,
        )?;
        flags.push(dry == 1);
        scenery.push(Tile {
            center,
            radius,
            reach,
            id: id as usize,
            far: a..b,
        });
        last = b;
    }
    require(last == len)?;
    Ok((scenery, flags.into_boxed_slice()))
}
fn valid_draw(b: &[u8], width: u32, nv: u32) -> bool {
    match width {
        2 => {
            b.len() % 2 == 0
                && b.chunks_exact(2)
                    .all(|a| (u16::from_le_bytes([a[0], a[1]]) as u32) < nv.min(65535))
        }
        4 => {
            b.len() % 4 == 0
                && b.chunks_exact(4)
                    .all(|a| u32::from_le_bytes([a[0], a[1], a[2], a[3]]) < nv)
        }
        _ => false,
    }
}
fn read<U: Upload>(device: &U, src: &Source, path: &Path) -> io::Result<Layer<U::Buffer>> {
    let mut file = open(path)?;
    let mut tag = [0u8; 8];
    let mut key = [0u8; 32];
    file.read_exact(&mut tag)?;
    file.read_exact(&mut key)?;
    require(&tag == MAGIC && key == src.key)?;
    let mut c = Chunks::new(&mut file, key);
    let mut pages = vec![];
    let mut rem = src.count;
    while rem[0] > 0 {
        let info = c.fixed::<4>()?;
        let [nv, ni, nt, width] = info;
        shape(&mut rem, info)?;
        let (scenery, dry) = tiles(&c.raw::<[u32; 9]>(nt as usize)?, ni)?;
        let v = device.take(true, nv as usize * 24, &mut c, |_| true)?;
        let i = device.take(false, ni as usize * width as usize, &mut c, |b| {
            valid_draw(b, width, nv)
        })?;
        pages.push(Page {
            v,
            i,
            scenery,
            dry,
            len: ni,
            small: width == 2,
        });
    }
    let [s, l, t] = c.fixed::<3>()?.map(|n| n as usize);
    require([s, l, t].into_iter().all(|n| n <= MAX_META))?;
    let tail = C2Tail {
        shells: c.raw(s)?,
        lamps: c.raw(l)?,
        trees: c.raw(t)?,
    };
    require(c.file.read(&mut [0])? == 0)?;
    Ok(Layer { pages, tail })
}

// Full bypasses Geometry::page. The only representable source is a pure
// district page. In particular a terrain tile must never be silently dropped.
fn source_page(m: &Mesh) -> io::Result<()> {
    let (nv, ni) = (m.vertices.len(), m.indices.len());
    require(
        nv <= MAX_V
            && ni <= MAX_I
            && m.scenery.len() <= MAX_T
            && m.tiles.is_empty()
            && !m.scenery.is_empty()
            && m.cut == 0
            && m.glass_start == 0
            && m.casters == (0..ni as u32)
            && FacadeVertex::supports(m)
            && m.indices.iter().all(|&i| (i as usize) < nv),
    )
}

fn prepare<U: Upload>(d: &U, src: &Source, file: &mut File) -> io::Result<Layer<U::Buffer>> {
    file.write_all(MAGIC)?;
    file.write_all(&src.key)?;
    let mut c = Chunks::new(file, src.key);
    let mut pages = vec![];
    let mut rem = src.count;
    let mut build = |m: Mesh| -> io::Result<()> {
        let (nv, ni) = (m.vertices.len(), m.indices.len());
        source_page(&m)?;
        let small = stream::small_indices(&m);
        let info = [
            nv as u32,
            ni as u32,
            m.scenery.len() as u32,
            if small { 2 } else { 4 },
        ];
        shape(&mut rem, info)?;
        let dry = MirrorFlags::new(&m, true).scenery;
        let mut rows = Vec::with_capacity(m.scenery.len());
        for (t, &flag) in m.scenery.iter().zip(&dry) {
            let [x, y, z] = t.center.to_array().map(f32::to_bits);
            rows.push([
                x,
                y,
                z,
                t.radius.to_bits(),
                t.reach.to_bits(),
                u32::try_from(t.id).map_err(|_| io::ErrorKind::InvalidData)?,
                t.far.start,
                t.far.end,
                flag as u32,
            ]);
        }
        let (scenery, dry) = tiles(&rows, ni as u32)?;
        let mut packed = Vec::<[u32; 6]>::new();
        packed
            .try_reserve_exact(nv)
            .map_err(|_| io::ErrorKind::OutOfMemory)?;
        packed.extend(
            m.vertices
                .iter()
                .map(|v| bytemuck::cast::<_, [u32; 6]>(FacadeVertex::encode(v))),
        );
        drop(m.vertices);
        let ix = city261::local_indices(&packed, &m.indices, src.mode)
            .ok_or(io::ErrorKind::InvalidData)?;
        require(
            ix.len() == ni
                && ix.iter().zip(&m.indices).all(|(&a, &b)| {
                    (a as usize) < nv
                        && (!small || a < 65535)
                        && packed[a as usize] == packed[b as usize]
                }),
        )?;
        drop(m.indices);
        c.write(bytemuck::cast_slice(&info))?;
        c.write(bytemuck::cast_slice(&rows))?;
        let mut push = |vertex: bool, bytes: &[u8]| {
            c.write(bytes)?;
            d.copy(vertex, bytes)
        };
        let v = push(true, bytemuck::cast_slice(&packed))?;
        drop(packed);
        let i = if small {
            let shorts: Vec<_> = ix.into_iter().map(|x| x as u16).collect();
            push(false, bytemuck::cast_slice(&shorts))?
        } else {
            push(false, bytemuck::cast_slice(&ix))?
        };
        pages.push(Page {
            v,
            i,
            scenery,
            dry,
            len: ni as u32,
            small,
        });
        Ok(())
    };
    let mut result = Ok(());
    let tail = kovik::c2_unpack(src.bytes, &mut |m| {
        if result.is_ok() {
            result = build(m)
        }
    });
    result?;
    require(rem == [0, 0])?;
    let counts = [tail.shells.len(), tail.lamps.len(), tail.trees.len()];
    require(counts.iter().all(|&n| n <= MAX_META))?;
    c.write(bytemuck::cast_slice(&counts.map(|n| n as u32)))?;
    c.write(bytemuck::cast_slice(&tail.shells))?;
    c.write(bytemuck::cast_slice(&tail.lamps))?;
    c.write(bytemuck::cast_slice(&tail.trees))?;
    Ok(Layer { pages, tail })
}

fn layer<U: Upload>(device: &U, dir: &Path, src: &Source) -> Option<Layer<U::Buffer>> {
    let name = format!("c2-full-v4-{}-{}.layer", src.mode, hex(src.key));
    let path = dir.join(name);
    if let Ok(layer) = read(device, src, &path) {
        trace("full", src.mode, "hit", &path);
        return Some(layer);
    }
    let mut staged = None;
    let status = publish(&path, |file| {
        staged = Some(prepare(device, src, file)?);
        Ok(())
    });
    trace(
        "full",
        src.mode,
        if status.is_ok() {
            "rebuilt"
        } else {
            "uncached"
        },
        &path,
    );
    staged
}

fn embedded(studio: bool, has_pages: bool, present: impl FnMut(&str) -> bool) -> bool {
    !studio
        && !has_pages
        && !["ATLAS_REFERENCE", "ATLAS_DISTRICTS", "ATLAS_CLAY"]
            .into_iter()
            .any(present)
}

pub(in crate::gpu) fn load(d: &w::Device, city: &mut Mesh, out: &mut Vec<Geometry>) -> bool {
    if std::env::var("SKY261_C2").as_deref() != Ok("full") {
        return false;
    }
    let Ok(mode) = std::env::var("SKY261_C") else {
        return false;
    };
    if !embedded(sky_world::plan::studio_attached(), !out.is_empty(), |k| {
        std::env::var_os(k).is_some()
    }) {
        return false;
    }
    let Some(dir) = directory("full", &mode) else {
        return false;
    };
    for (id, (bytes, lights)) in kovik::c2_layers().into_iter().enumerate() {
        let stage = Source::new(bytes, id as u32, &mode)
            .ok()
            .and_then(|src| layer(d, &dir, &src));
        if let Some(layer) = stage {
            out.extend(layer.pages.into_iter().map(Page::geometry));
            kovik::c2_restore(city, layer.tail);
        } else {
            kovik::c2_original(city, bytes, &mut |m| out.push(Geometry::district(d, m)));
        }
        city.lights.extend(
            lights
                .chunks_exact(16)
                .map(bytemuck::pod_read_unaligned::<[f32; 4]>),
        );
    }
    true
}

// C2_OFFLINE_VERIFIER
// Explicit CPU-only preparation in the same Dev test executable that will
// read the files. No adapter, GPU queue or renderer is requested.
#[cfg(all(test, target_os = "macos"))]
#[test]
#[ignore = "opt-in offline C2 layer preparation with SKY261_C2_PREPARE=1"]
fn c2_prepare() {
    if std::env::var("SKY261_C2_PREPARE").as_deref() != Ok("1") {
        eprintln!("C2 prepare skipped (set SKY261_C2_PREPARE=1)");
        return;
    }
    assert!(
        ["ATLAS_CLAY", "ATLAS_REFERENCE", "ATLAS_DISTRICTS"]
            .iter()
            .all(|k| std::env::var_os(k).is_none()),
        "C2 prepares only the embedded district layers"
    );
    assert!(
        !sky_world::plan::studio_attached(),
        "C2 cannot prepare Studio overlays"
    );
    let mode = std::env::var("SKY261_C").expect("SKY261_C=d04|near|plane|plane_strict");
    let dir = directory("full", &mode).expect("SKY261_C2=full and existing absolute SKY261_C2_DIR");
    struct Cpu;
    impl Upload for Cpu {
        type Buffer = Vec<Digest>;
        fn copy(&self, _: bool, bytes: &[u8]) -> io::Result<Self::Buffer> {
            Ok(bytes.chunks(BLOCK).map(super::digest).collect())
        }
        fn take(
            &self,
            _: bool,
            size: usize,
            c: &mut Chunks,
            check: impl Fn(&[u8]) -> bool,
        ) -> io::Result<Self::Buffer> {
            let mut parts = Vec::with_capacity(size.div_ceil(BLOCK));
            c.scan(size, check, |bytes| parts.push(super::digest(bytes)))?;
            Ok(parts)
        }
    }
    let mut seen = 0;
    for (id, (bytes, _)) in kovik::c2_layers().into_iter().enumerate() {
        let src = Source::new(bytes, id as u32, &mode).expect("valid KOVIK005");
        let path = dir.join(format!("c2-full-v4-{}-{}.layer", src.mode, hex(src.key)));
        let mut generated = None;
        publish(&path, |file| {
            generated = Some(prepare(&Cpu, &src, file)?);
            Ok(())
        })
        .expect("C2 preprocessing failed");
        let a = generated.unwrap();
        let b = read(&Cpu, &src, &path).expect("C2 preload check failed");
        assert_eq!(a.pages.len(), b.pages.len());
        for (x, y) in a.pages.iter().zip(&b.pages) {
            assert_eq!(
                (&x.v, &x.i, x.len, x.small, &x.dry),
                (&y.v, &y.i, y.len, y.small, &y.dry)
            );
            assert_eq!(x.scenery.len(), y.scenery.len());
            for (p, q) in x.scenery.iter().zip(&y.scenery) {
                assert_eq!(
                    (p.center, p.radius, p.reach, p.id, &p.far),
                    (q.center, q.radius, q.reach, q.id, &q.far)
                );
            }
        }
        assert_eq!(a.tail.shells, b.tail.shells);
        assert_eq!(a.tail.lamps, b.tail.lamps);
        assert_eq!(a.tail.trees, b.tail.trees);
        seen += a.pages.len();
        eprintln!(
            "C2 prepared {} layer {} pages={} bytes={}",
            mode,
            id + 1,
            a.pages.len(),
            path.metadata().unwrap().len()
        );
    }
    assert!(seen > 0);
    eprintln!("C2 verified {} prepared pages, mode={}", seen, mode);
}
