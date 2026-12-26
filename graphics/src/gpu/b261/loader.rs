//! Checked, page-local decoder for the historical SKYLOD04 Kovik experiment.
//! No global cache. The enclosing renderer must check terrain before publishing.
//! SKYLOD04 does not carry a source revision. Pin the audited geometry pairs,
//! then compare live vertices, topology and tile records to SKYPAGE1 directly.
use super::{Cluster, Data, Mesh};
use crate::world::survey::FacadeVertex;
use flate2::CrcReader;
use std::{
    fs::File,
    io::Read,
    path::{Path, PathBuf},
};

type Checked<T> = Result<T, String>;
const NONE: u32 = u32::MAX;
const FIXED: u32 = 1 << 31;
const DEFAULT_ROOT: &str = "/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data";

fn root() -> PathBuf {
    std::env::var_os("SKY261_B_DATA").map_or_else(|| PathBuf::from(DEFAULT_ROOT), PathBuf::from)
}

// Lengths bound allocation before parsing. CRC is an accidental corruption
// check on frozen binary geometry, never a substitute for matching live inputs.
#[derive(Clone, Copy)]
struct Pin(usize, u32);
const DISTRICTS: [(Pin, Pin); 22] = [
    (Pin(19926456, 0x4d6095e5), Pin(14803144, 0x7adbfd6f)), // 01
    (Pin(49970800, 0x754cf3d8), Pin(37721496, 0x67283b81)), // 02
    (Pin(2517168, 0x34110b6f), Pin(1028504, 0xfeb12d69)),   // 03
    (Pin(12962040, 0x997ca88b), Pin(8805932, 0x4faf7fed)),  // 04
    (Pin(50000012, 0x62726f13), Pin(37329932, 0x132c47e9)), // 05
    (Pin(49976996, 0x18ec4d0e), Pin(37882020, 0x287a285d)), // 06
    (Pin(49989032, 0xdc28b323), Pin(37603024, 0x168a0611)), // 07
    (Pin(49989764, 0x5edbe25c), Pin(37512612, 0xce3c87f7)), // 08
    (Pin(49991740, 0xb1278270), Pin(37369244, 0xb5f32765)), // 09
    (Pin(16005548, 0x5f0b4ca9), Pin(9357428, 0x88dbb4a9)),  // 10
    (Pin(15629416, 0xe8fbceac), Pin(10895960, 0x249b1ccd)), // 11
    (Pin(49988428, 0xc62101a0), Pin(37560476, 0x22128900)), // 12
    (Pin(49989328, 0x10b8dac5), Pin(37459140, 0xe6e2d835)), // 13
    (Pin(49989196, 0x7ef5ef78), Pin(37453868, 0xb6ec7cc6)), // 14
    (Pin(49987880, 0x7c65f754), Pin(37429492, 0xb85b9bc7)), // 15
    (Pin(49990408, 0xc70b4041), Pin(37727628, 0x1d9c792f)), // 16
    (Pin(49992932, 0x55bebc75), Pin(37712320, 0xcec7fc21)), // 17
    (Pin(49366636, 0x161f27be), Pin(34548668, 0x256605f1)), // 18
    (Pin(49971244, 0x221097b3), Pin(36535708, 0x47b79c40)), // 19
    (Pin(49960084, 0x8caa582c), Pin(36189472, 0x36e99d26)), // 20
    (Pin(13896588, 0x6446c446), Pin(10046076, 0x52ac4a4d)), // 21
    (Pin(14288692, 0x329ece15), Pin(9598028, 0xa05eb935)),  // 22
];
const TERRAIN: Pin = Pin(147282592, 0x1fbdaac3);

struct Input {
    file: CrcReader<File>,
    pin: Pin,
}

impl Input {
    fn open(path: &Path, pin: Pin) -> Checked<Self> {
        let f = File::open(path).map_err(|e| format!("{}: {e}", path.display()))?;
        let meta = f.metadata().map_err(|e| e.to_string())?;
        if !meta.is_file() || meta.len() != pin.0 as u64 {
            return Err(format!("unexpected geometry size: {}", path.display()));
        }
        Ok(Self {
            file: CrcReader::new(f),
            pin,
        })
    }

    fn read(&mut self, out: &mut [u8]) -> Checked<()> {
        self.file.read_exact(out).map_err(|e| e.to_string())
    }

    fn finish(mut self) -> Checked<()> {
        if self.file.crc().amount() as usize != self.pin.0
            || self.file.crc().sum() != self.pin.1
            || self.file.read(&mut [0]).map_err(|e| e.to_string())? != 0
        {
            return Err("unverified geometry revision".into());
        }
        Ok(())
    }
}

// Do not materialize the 147 MB terrain reference or duplicate a district.
// Ground::new consumes only xyz + indices. It never reads baked sunlight.
fn matches_mesh(path: &Path, pin: Pin, mesh: &Mesh, terrain: bool) -> Checked<()> {
    let mut f = Input::open(path, pin)?;
    let mut h = [0_u32; 5];
    f.read(bytemuck::cast_slice_mut(&mut h))?;
    if bytemuck::cast_slice::<_, u8>(&h[..2]) != b"SKYPAGE1"
        || mesh.vertices.len() != h[2] as usize
        || mesh.indices.len() != h[3] as usize
        || mesh.scenery.len() != h[4] as usize
        || mesh.indices.len() % 3 != 0
    {
        return Err("source page counts, topology or magic changed".into());
    }
    let mut scratch = vec![0_u8; 44 * 8192];
    for vertices in mesh.vertices.chunks(8192) {
        let bytes = bytemuck::cast_slice::<_, u8>(vertices);
        let block = &mut scratch[..bytes.len()];
        f.read(block)?;
        let same = if terrain {
            vertices
                .iter()
                .zip(block.chunks_exact(44))
                .all(|(v, raw)| bytemuck::bytes_of(&v.p) == &raw[..12])
        } else {
            bytes == block
        };
        if !same {
            return Err("live positions or attributes changed".into());
        }
    }
    for bytes in bytemuck::cast_slice::<_, u8>(&mesh.indices).chunks(scratch.len()) {
        let block = &mut scratch[..bytes.len()];
        f.read(block)?;
        if bytes != block {
            return Err("live index stream changed".into());
        }
    }
    for tile in &mesh.scenery {
        let mut stored = [0_u32; 7];
        f.read(bytemuck::cast_slice_mut(&mut stored))?;
        let [x, y, z] = tile.center.to_array().map(f32::to_bits);
        if stored
            != [
                x,
                y,
                z,
                tile.radius.to_bits(),
                tile.reach.to_bits(),
                tile.far.start,
                tile.far.end,
            ]
        {
            return Err("live tile bounds or reach changed".into());
        }
    }
    f.finish()
}

pub(super) fn terrain_valid(mesh: &Mesh) -> Checked<()> {
    if !cfg!(target_endian = "little") {
        return Err("SKYPAGE1 requires little endian".into());
    }
    matches_mesh(&root().join("pages/page99.bin"), TERRAIN, mesh, true)
}

pub(super) fn load(id: usize, mesh: &Mesh, facade: bool) -> Checked<Data> {
    if !cfg!(target_endian = "little")
        || !(1..=DISTRICTS.len()).contains(&id)
        || !facade
        || !FacadeVertex::supports(mesh)
    {
        return Err("requires a standalone Kovik facade district".into());
    }
    let dir = root();
    let (raw, lod) = DISTRICTS[id - 1];
    matches_mesh(
        &dir.join(format!("pages/page{id:02}.bin")),
        raw,
        mesh,
        false,
    )?;
    let mut f = Input::open(&dir.join(format!("lod/page{id:02}.lod")), lod)?;
    let mut words = vec![0u32; lod.0 / 4];
    f.read(bytemuck::cast_slice_mut(&mut words))?;
    f.finish()?;
    decode(id, mesh, &words)
}

fn take<'a, T: bytemuck::Pod>(src: &mut &'a [u32], count: u32) -> Checked<&'a [T]> {
    let n = (count as usize)
        .checked_mul(std::mem::size_of::<T>() / 4)
        .ok_or("record size")?;
    let (head, tail) = src.split_at_checked(n).ok_or("truncated records")?;
    *src = tail;
    bytemuck::try_cast_slice(head).map_err(|_| "misaligned records".into())
}

fn sphere(words: &[u32]) -> Checked<[f32; 4]> {
    let s = [words[0], words[1], words[2], words[3]].map(f32::from_bits);
    if s.iter().any(|x| !x.is_finite()) || s[3] < 0. {
        return Err("invalid cluster sphere".into());
    }
    Ok(s)
}

// A group must replace non-empty sets on both sides at exactly the same
// threshold. Synchronized group switches alone cannot rule out open seams.
fn clusters(
    raw: &[[u32; 19]],
    groups: &[[u32; 6]],
    levels: u32,
    total: u32,
    leaves: usize,
) -> Checked<Vec<Cluster>> {
    let mut out = Vec::with_capacity(raw.len());
    let mut members = vec![[0_u32; 2]; groups.len()];
    let (mut next, mut level, mut fine) = (0u32, 0u32, 0usize);
    for r in raw {
        let c = Cluster {
            bounds: sphere(&r[..4])?,
            own: sphere(&r[4..8])?,
            parent: sphere(&r[8..12])?,
            error: f32::from_bits(r[12]),
            parent_error: f32::from_bits(r[13]),
            first: r[14],
            count: r[15],
        };
        let (here, up, down) = (r[16], r[17], r[18]);
        if c.first != next
            || !(1..=128).contains(&c.count)
            || here < level
            || here > levels
            || (here == 0) != (down == NONE)
            || (here == 0) != (c.error == 0.)
            || !c.error.is_finite()
            || c.error < 0.
            || !(c.parent_error > c.error)
            || (up == NONE) != (c.parent_error == f32::INFINITY)
        {
            return Err(format!(
                "invalid range, error or level at cluster {}",
                out.len()
            ));
        }
        if here == 0 {
            fine += c.count as usize;
        }
        next = next.checked_add(c.count).ok_or("range overflow")?;
        level = here;
        for (slot, id, bounds, error) in
            [(0, up, c.parent, c.parent_error), (1, down, c.own, c.error)]
        {
            if id == NONE {
                continue;
            }
            let g = groups.get(id as usize).ok_or("group out of bounds")?;
            if sphere(&g[..4])? != bounds
                || f32::from_bits(g[4]) != error
                || !(0.8..=1.).contains(&f32::from_bits(g[5]))
            {
                return Err("group mismatch".into());
            }
            members[id as usize][slot] += c.count;
        }
        if up != NONE && !inside(c.own, c.parent) {
            return Err("non-nested group spheres".into());
        }
        out.push(c);
    }
    if fine != leaves || next != total || members.iter().any(|&[old, new]| new == 0 || old <= new) {
        return Err("incomplete hierarchy".into());
    }
    Ok(out)
}

fn decode(id: usize, mesh: &Mesh, words: &[u32]) -> Checked<Data> {
    let (h, mut src) = words.split_at_checked(11).ok_or("LOD header")?;
    if bytemuck::cast_slice::<_, u8>(&h[..2]) != b"SKYLOD04"
        || h[7] as usize != id
        || h[6] > 24
        || h[2] == 0
        || h[2] > 8192
        || h[3] == 0
        || h[3] > 1_100_000
        || h[4] as usize > mesh.vertices.len()
        || h[9] > h[2]
    {
        return Err("unrecognized district hierarchy".into());
    }
    let records = take::<[u32; 19]>(&mut src, h[2])?;
    let triangles = take::<[u32; 4]>(&mut src, h[3])?;
    // This variant switches levels. Morph targets and spots are never read.
    take::<[u32; 4]>(&mut src, h[3])?;
    let groups = take::<[u32; 6]>(&mut src, h[9])?;
    take::<[f32; 3]>(&mut src, h[10])?;
    let positions = take::<[f32; 3]>(&mut src, h[4])?;
    let samples = take::<u32>(&mut src, h[5])?;
    let tints = take::<[u32; 4]>(&mut src, h[8])?;
    if !src.is_empty()
        || samples.iter().any(|&s| {
            if s & FIXED == 0 {
                s as usize >= mesh.vertices.len()
            } else {
                (s & !FIXED) as usize >= mesh.indices.len() / 3
            }
        })
        || tints.iter().any(|t| {
            t[0] as usize >= mesh.vertices.len()
                || t[1..].iter().any(|&x| !f32::from_bits(x).is_finite())
        })
        || positions.iter().flatten().any(|x| !x.is_finite())
    {
        return Err("invalid geometry tables".into());
    }
    let mut clusters = clusters(records, groups, h[6], h[3], mesh.indices.len() / 3)?;
    apply_mend(id, &mut clusters)?;
    let capacity = triangles.len() * 3;
    let mut indices = Vec::with_capacity(capacity);
    let mut vertices = Vec::with_capacity(mesh.vertices.len() * 24);

    // Reuse vertices across the entire page by (welded position, face).
    // Faces at a position form a short linked list. Fixed ribbons use a
    // separate namespace: their UVs and distinct source normals are retained.
    let mut fixed = vec![NONE; mesh.vertices.len()];
    let mut heads = vec![NONE; positions.len()];
    let mut links = Vec::<[u32; 2]>::with_capacity(mesh.vertices.len());
    for &[a, b, c, face] in triangles {
        if face == NONE {
            for p in [a, b, c] {
                let slot = fixed.get_mut(p as usize).ok_or("bad fixed corner")?;
                if *slot == NONE {
                    *slot = links.len() as u32;
                    links.push([NONE, NONE]);
                    vertices.extend_from_slice(bytemuck::bytes_of(&FacadeVertex::encode(
                        &mesh.vertices[p as usize],
                    )));
                }
                indices.push(*slot);
            }
            continue;
        }
        let mut v = if let Some(&sample) = samples.get(face as usize) {
            *mesh
                .vertices
                .get(sample as usize)
                .ok_or("bad face sample")?
        } else {
            let &[sample, r, g, b] = tints.get(face as usize - samples.len()).ok_or("bad tint")?;
            let mut v = mesh.vertices[sample as usize];
            v.paint[..3].copy_from_slice(&[r, g, b].map(f32::from_bits));
            v
        };
        for p in [a, b, c] {
            let head = heads.get_mut(p as usize).ok_or("bad welded corner")?;
            let mut slot = *head;
            while slot != NONE && links[slot as usize][0] != face {
                slot = links[slot as usize][1];
            }
            if slot == NONE {
                slot = links.len() as u32;
                links.push([face, *head]);
                *head = slot;
                v.p = positions[p as usize];
                vertices.extend_from_slice(bytemuck::bytes_of(&FacadeVertex::encode(&v)));
            }
            indices.push(slot);
        }
    }
    Ok(Data {
        vertices,
        indices,
        clusters,
    })
}

// Use double precision *before* subtraction. A relative tolerance on the
// parent radius can be larger than the near plane of a cockpit projection.
fn inside(a: [f32; 4], b: [f32; 4]) -> bool {
    let d = f64::from(b[3]) - f64::from(a[3]);
    d >= 0.
        && (0..3)
            .map(|k| (f64::from(a[k]) - f64::from(b[k])).powi(2))
            .sum::<f64>()
            <= d * d
}

/// Check live thresholds again at upload, including any optional post-load
/// edits. Root groups have no parent. B1 uses 1e30 on the GPU for +infinity.
pub(super) fn strict_spheres(clusters: &[Cluster]) -> Checked<()> {
    if clusters.is_empty() {
        return Err("empty hierarchy".into());
    }
    for (i, c) in clusters.iter().enumerate() {
        if [c.bounds, c.own, c.parent]
            .iter()
            .any(|s| s[3] < 0. || s.iter().any(|x| !x.is_finite()))
            || !(0.0..=1.0e8).contains(&c.error)
            || !(c.parent_error > c.error)
            || (c.parent_error != f32::INFINITY
                && c.parent_error != 1.0e30
                && (c.parent_error > 1.0e8 || !inside(c.own, c.parent)))
        {
            return Err(format!("unsafe sphere or threshold at cluster {i}"));
        }
    }
    Ok(())
}

// The offline table carries **only** group thresholds and the assignments
// of groups to clusters. It was built from and is checked against exactly
// the unmodified SKYLOD04 (or base.packed) cluster stream. No geometry, index,
// shading or ordering changes. See B2/r3/make.rs for the derivation.
fn revision(bytes: &[u8]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(bytes);
    c.sum()
}

const TABLE: &[u8] = include_bytes!("mend.bin");
const TABLE_CRC: u32 = 0xdafaf963;
fn amend(id: usize, clusters: &mut [Cluster], light: bool, bytes: &[u8]) -> Checked<()> {
    if id >= 23 || bytes.len() < 104 || &bytes[..8] != b"B2MEND01" || revision(bytes) != TABLE_CRC {
        return Err("unverified seam table revision".into());
    }
    let word = |i: usize| u32::from_le_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
    let start = word(id + 2) as usize;
    let end = word(id + 3) as usize;
    if start < 26
        || end > bytes.len() / 4
        || end < start + 6
        || word(start) as usize != id
        || word(start + 1) as usize != clusters.len()
        || revision(bytemuck::cast_slice(clusters)) != word(start + 3)
    {
        return Err("stale cluster assignments".into());
    }
    let ng = word(start + 2) as usize;
    if ng == 0 || ng >= 65536 || end != start + 6 + ng * 6 + clusters.len() {
        return Err("seam table extent".into());
    }
    let assign = |g: usize, bounds: &mut [f32; 4], error: &mut f32| -> Checked<()> {
        if !(1..=ng).contains(&g) {
            return Err("seam group id".into());
        }
        let first = start + 6 * g;
        let s = std::array::from_fn(|i| f32::from_bits(word(first + i)));
        let e = f32::from_bits(word(first + 4 + usize::from(light)));
        if !inside(*bounds, s) || !(e >= *error) {
            return Err("seam patch loosens a cut".into());
        }
        *bounds = s;
        *error = e;
        Ok(())
    };
    for (i, c) in clusters.iter_mut().enumerate() {
        let pair = word(start + 6 + ng * 6 + i);
        let up = (pair & 65535) as usize;
        let down = (pair >> 16) as usize;
        if (up == 0) != (c.parent_error == f32::INFINITY) || (down == 0) != (c.error == 0.) {
            return Err("seam group ownership".into());
        }
        if up != 0 {
            assign(up, &mut c.parent, &mut c.parent_error)?;
        }
        if down != 0 {
            assign(down, &mut c.own, &mut c.error)?;
        }
    }
    if revision(bytemuck::cast_slice(clusters)) != word(start + 4 + usize::from(light)) {
        return Err("seam thresholds changed".into());
    }
    Ok(())
}

pub(super) fn apply_mend(id: usize, clusters: &mut [Cluster]) -> Checked<()> {
    strict_spheres(clusters)?;
    let light = match std::env::var("SKY261_B_MEND").as_deref() {
        Ok("1") => false,
        Ok("light") => true,
        _ => return Ok(()),
    };
    if matches!(
        std::env::var("SKY261_B6").as_deref(),
        Ok("hold" | "1" | "snap2")
    ) {
        return Err("choose one seam repair, B2 or B6".into());
    }
    amend(id, clusters, light, TABLE)?;
    strict_spheres(clusters)
}

// B6/r2, appended by its apply.py. The change of shape needs tables that
// `load` skips. They are read through the same Input and the same Pin. Only
// words that have passed are handed out, with the pin they passed, and the caller
// never reopens the file.
fn pinned(path: &Path, pin: Pin) -> Checked<(Vec<u32>, (usize, u32))> {
    let mut f = Input::open(path, pin)?;
    let mut words = vec![0u32; pin.0 / 4];
    f.read(bytemuck::cast_slice_mut(&mut words))?;
    f.finish()?;
    Ok((words, (pin.0, pin.1)))
}
pub(super) fn morph_words(id: usize) -> Checked<(Vec<u32>, (usize, u32))> {
    if id == 0 {
        // The hierarchy of B2/r2 with the ends of each change, see bake/main.rs.
        const BASE: Pin = Pin(261002316, 0x062d2efb);
        let dir = std::env::var_os("SKY261_B6_DATA").map_or_else(|| PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/Arc07-261/jobs/B6/r2/data"), PathBuf::from);
        return pinned(&dir.join("page00.lod"), BASE);
    }
    let &(_, lod) = DISTRICTS.get(id.wrapping_sub(1)).ok_or("no such district")?;
    pinned(&root().join(format!("lod/page{id:02}.lod")), lod)
}
