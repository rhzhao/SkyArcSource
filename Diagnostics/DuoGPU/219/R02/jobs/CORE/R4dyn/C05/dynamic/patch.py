"""C05 R4dyn · --dynamic219 source-mesh revision for a separate 222 diagnostic clone
(source D/packages/dev221c/proof/src; world.rs and kovik.rs equal 220 byte for byte).

apply(root)       adds graphics/src/world/dyn219.rs (new file) only.
apply_hooks(root) for C03 (sole public wiring author): world.rs gets
                  `pub(crate) mod dyn219;`; world/kovik.rs gets the record,
                  packet-end, shell and lamp hooks and the prescan in
                  districts(). Unarmed (no --dynamic219), every hook is one
                  branch on a local bool or an unarmed slot: the vertex
                  stream is the original. scene.rs and trial.rs stay with
                  C03 (see hooks.md); this file does not touch them.
revert(root)      restores both files byte for byte and removes dyn219.rs.

Refuses: D/work/app (fixed 220), the baseline, packages, anything outside
D/work, drifted anchors (each must occur exactly once), a second apply.
D comes from the D environment variable or the fixed 219/R02 path.
No top-level side effects.
"""
from pathlib import Path
import hashlib
import os

HERE = Path(__file__).resolve().parent
SRC = HERE / 'dyn219.rs'
REL = 'graphics/src/world/dyn219.rs'
WORLD = 'graphics/src/world.rs'
KOVIK = 'graphics/src/world/kovik.rs'
TAG = '// DYN219 (C05 R4dyn, diagnostic only)'

WORLD_EDITS = [('pub(crate) mod kovik;\n', 'pub(crate) mod kovik;\n' + TAG + ': --dynamic219 source revision of K06-340.\npub(crate) mod dyn219;\n')]

PUSH_FN = '''
''' + TAG + ''': the same vertex code as append_city, for a
// revised record. Kept byte-for-byte equivalent to the loop body below.
fn push_dyn219(m: &mut Mesh, f: &super::dyn219::Face) {
    let n = f.n as usize;
    let points = &f.q[..n];
    let ribbon = (24..=27).contains(&f.k);
    let [s, t, w] = f.ribbon;
    let [r, g, b] = f.rgb.map(|c| (c as f32 / 255.).powi(2));
    let part = [3.5, 3.51, 3.52, 3.53][f.detail as usize];
    let i = m.vertices.len() as u32;
    let mut normal = [0.6, -0.8, 0.];
    if (54..=60).contains(&f.k) {
        let a = Vec3::from(points[0]);
        let ab = Vec3::from(points[1]) - a;
        let ac = Vec3::from(points[2]) - a;
        if let Some(unit) = ab.cross(ac).try_normalize() {
            normal = unit.to_array();
        }
    }
    for (j, &p) in points.iter().enumerate() {
        let paint = if ribbon {
            [[s, s, t, t][j], [-0.5, 0.5, 0.5, -0.5][j] * w, w, f.k as f32]
        } else {
            [r, g, b, f.k as f32]
        };
        m.vertices.push(Vertex { p, n: normal, paint, part });
    }
    m.indices.extend([i, i + 1, i + 2]);
    if n == 4 {
        m.indices.extend([i, i + 2, i + 3]);
    }
}

fn append_city('''

KOVIK_EDITS = [
    ('\nfn append_city(', PUSH_FN),
    ('''    #[cfg(test)]
    let clay = std::env::var_os("ATLAS_CLAY").is_some();
    for _ in 0..faces {''', '''    #[cfg(test)]
    let clay = std::env::var_os("ATLAS_CLAY").is_some();
    ''' + TAG + ''': checked once per packet.
    let dyn219 = super::dyn219::active();
    for record in 0..faces {'''),
    ('''        let [r, g, b] = [r, g, b].map(|c| (c as f32 / 255.).powi(2));
        let part = [3.5, 3.51, 3.52, 3.53][detail as usize];''', '''        if dyn219 {
            let mut fq = [[0f32; 3]; 4];
            fq[..n as usize].copy_from_slice(points);
            let face = super::dyn219::Face { n, detail, k, rgb: [r, g, b], q: fq, ribbon: [s, t, w] };
            let mut out = Vec::new();
            if super::dyn219::with(|d| d.face(record, face, &mut out)).is_none() {
                out.push(face);
            }
            for f in &out {
                push_dyn219(m, f);
            }
            continue;
        }
        let [r, g, b] = [r, g, b].map(|c| (c as f32 / 255.).powi(2));
        let part = [3.5, 3.51, 3.52, 3.53][detail as usize];'''),
    ('''    assert_eq!(counts, (nv, ni));
    if let Some(push) = emit {''', '''    assert_eq!(counts, (nv, ni));
    if dyn219 {
        let mut out = Vec::new();
        super::dyn219::with(|d| d.end_packet(&mut out));
        let m = if emit.is_some() { &mut batch } else { &mut *scene };
        for f in &out {
            push_dyn219(m, f);
        }
    }
    if let Some(push) = emit {'''),
    ('''    m.shells
        .extend(city.slab().into_iter().map(reflection::import));
    m.lamps
        .extend(city.slab().into_iter().map(glam::Vec4::from_array));''', '''    let mut shells: Vec<[f32; 12]> = city.slab();
    let lamps: Vec<[f32; 4]> = city.slab();
    if dyn219 {
        super::dyn219::with(|d| {
            if let Some(p) = d.packet() {
                d.shells(p, &mut shells);
                d.lamps(p, &lamps);
            }
        });
    }
    m.shells.extend(shells.into_iter().map(reflection::import));
    m.lamps.extend(lamps.into_iter().map(glam::Vec4::from_array));'''),
    ('''    for (bytes, lights) in layers {
        append_city(m, true, bytes, Some(&mut emit));''', '''    ''' + TAG + ''': decide before any packet is decoded.
    if super::dyn219::active() {
        let existing: Vec<[f32; 12]> = m
            .shells
            .iter()
            .map(|s| [s.center.x, s.center.y, s.center.z, s.extent.x, s.extent.y, s.extent.z, s.axis.x, s.axis.y, 0., 0., 0., 0.])
            .collect();
        let six: Vec<[f32; 4]> = layers[5].1.chunks_exact(16).map(bytemuck::pod_read_unaligned::<[f32; 4]>).collect();
        let terrain = super::dyn219::Terrain { ground: sky_world::ground, water: sky_world::water };
        super::dyn219::with(|d| d.prescan(&mut ZlibDecoder::new(layers[5].0), &six, &existing, terrain));
    }
    for (index, (bytes, lights)) in layers.into_iter().enumerate() {
        super::dyn219::with(|d| d.begin_packet(index as u8));
        append_city(m, true, bytes, Some(&mut emit));'''),
]


def _d():
    return Path(os.environ.get('D', '/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')).resolve()


def _root(root):
    root = Path(root).resolve()
    d = _d()
    for ro in (d / 'work/app', d / 'baseline', d / 'packages'):
        if root == ro or ro in root.parents:
            raise ValueError(f'{root} is read only ({ro}); use a separate diagnostic clone')
    if (d / 'work') not in root.parents:
        raise ValueError(f'{root} is not under {d / "work"}; refusing')
    for rel in (WORLD, KOVIK):
        if not (root / rel).is_file():
            raise ValueError(f'{root / rel} missing; refusing')
    return root


# The 221c (= 220) originals the anchors were written against.
EXPECT = {
    WORLD: 'eac84cd573a81be2',
    KOVIK: 'cde4d77df228e95b',
}


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _edit(text, edits, name):
    for old, new in edits:
        n = text.count(old)
        if n != 1:
            raise ValueError(f'{name}: anchor found {n} times: {old[:60]!r}')
        text = text.replace(old, new)
    return text


def apply(root):
    root = _root(root)
    dst = root / REL
    body = SRC.read_bytes()
    if dst.exists():
        raise ValueError(f'{REL} exists; refusing a second apply')
    with open(dst, 'xb') as f:
        f.write(body)
    return _sha(body)


def apply_hooks(root):
    root = _root(root)
    if not (root / REL).is_file():
        raise ValueError('apply(root) first')
    w, k = root / WORLD, root / KOVIK
    for rel, want in EXPECT.items():
        got = _sha((root / rel).read_bytes())[:16]
        if got != want:
            raise ValueError(f'{rel}: sha256 {got}... is not the 221c original {want}...; refusing')
    ws, ks = w.read_text(), k.read_text()
    if TAG in ws or TAG in ks:
        raise ValueError('DYN219 hooks already present; refusing')
    nw, nk = _edit(ws, WORLD_EDITS, WORLD), _edit(ks, KOVIK_EDITS, KOVIK)
    (root / (WORLD + '.c05r4.orig')).write_text(ws)
    (root / (KOVIK + '.c05r4.orig')).write_text(ks)
    w.write_text(nw)
    k.write_text(nk)


def revert(root):
    root = _root(root)
    for rel in (WORLD, KOVIK):
        o = root / (rel + '.c05r4.orig')
        if o.exists():
            (root / rel).write_text(o.read_text())
            o.unlink()
        elif TAG in (root / rel).read_text():
            raise ValueError(f'{rel}: hooks present but no saved original; refusing')
    dst = root / REL
    if dst.exists():
        if dst.read_bytes() != SRC.read_bytes():
            raise ValueError(f'{REL} differs from C05 source; refusing to delete')
        dst.unlink()
