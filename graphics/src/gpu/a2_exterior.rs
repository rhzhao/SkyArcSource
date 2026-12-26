//! Sky261 A2. Inherit the visible layer on a retired building facade.
//! The survey has shared corners. Keep triangles, indices, normals and base
//! paint in place, and restore the exact material number before interpolation.
//! A read-only side table follows the last escape link in flightTree. Rebuild
//! it from the same Mesh as the draw on each upload. No frame state is cached.
use crate::world::{Mesh, Vertex};
use std::{borrow::Cow, collections::BTreeMap};

type Word = [f32; 4];
type Point = [f32; 3];
const NEAR: f32 = 2500.;
const SAMPLES: usize = 256;
const RECORDS: usize = 1 + 4 * 6; // box frame + four sides, each with up to two tile owners
const TAG: f32 = 8192.;
const FACET: Point = [0.6, -0.8, 0.];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Mode {
    Off,
    Finish,
    Full,
    Lit,
}
fn parse(value: Option<&str>) -> Mode {
    match value {
        Some("1") => Mode::Full,
        Some("finish") => Mode::Finish,
        Some("lit") => Mode::Lit,
        _ => Mode::Off,
    }
}

fn valid(v: &Vertex) -> bool {
    v.part == 3.5
        && v.p.iter().all(|f| f.is_finite() && f.abs() < 32768.)
        && v.paint[..3].iter().all(|c| (0. ..=1.).contains(c))
}
fn wall(v: &Vertex) -> bool {
    matches!(v.paint[3], 1.25 | 2.25 | 3.25 | 4.25 | 5.25) && v.n == FACET && valid(v)
}
fn cell(a: f32) -> i32 {
    (a / 32.).floor() as i32
}

#[derive(Clone, Copy, Default)]
struct Hit {
    d: f32,
    owner: usize,
    paint: Word,
}

struct Side {
    origin: Point,
    tangent: [f32; 2],
    width: f32,
    height: f32,
    samples: Box<[Hit; SAMPLES]>,
}
impl Side {
    fn normal(&self) -> [f32; 2] {
        [self.tangent[1], -self.tangent[0]]
    }
    // A Hammersley quadrature on the *physical* wall rectangle. Project each
    // actual triangle, discarding backfaces, edge-on trim and unrelated planes.
    // Depth along the wall normal picks one exterior material per area sample.
    fn project(&mut self, pts: [Point; 3], paint: Word, owner: usize) {
        let [tx, tz] = self.tangent;
        let [x, y, z] = self.origin;
        let q = pts.map(|p| {
            let (dx, dz) = (p[0] - x, p[2] - z);
            [
                (dx * tx + dz * tz) / self.width,
                (p[1] - y) / self.height,
                dx * tz - dz * tx,
            ]
        });
        let [a, b, c] = q;
        let d0 = a[2].min(b[2]).min(c[2]);
        let d1 = a[2].max(b[2]).max(c[2]);
        if d0 < 0.012 || d1 > 1.85 || d1 - d0 > 0.025 {
            return;
        }
        let (du, dv) = (b[0] - a[0], b[1] - a[1]);
        let (eu, ev) = (c[0] - a[0], c[1] - a[1]);
        // U x Y points into this box, so a front face has negative area.
        let area = du * ev - dv * eu;
        if area >= -1e-10 {
            return;
        }
        let from = (a[0].min(b[0]).min(c[0]) * SAMPLES as f32) as usize;
        let to = ((a[0].max(b[0]).max(c[0]) * SAMPLES as f32).ceil() as usize).min(SAMPLES);
        for j in from..to {
            let u = (j as f32 + 0.5) / SAMPLES as f32 - a[0];
            let v = ((j as u8).reverse_bits() as f32 + 0.5) / 256. - a[1];
            let f = u * ev - v * eu;
            let g = du * v - dv * u;
            if f > 0. || g > 0. || f + g < area {
                continue;
            }
            let d = a[2] + (f * (b[2] - a[2]) + g * (c[2] - a[2])) / area;
            let h = &mut self.samples[j];
            if d > h.d {
                *h = Hit { d, owner, paint };
            }
        }
    }
    fn encode(&self, mesh: &Mesh) -> Option<[Word; 6]> {
        let mut owners = BTreeMap::<usize, [Word; 2]>::new();
        let mut count = [0; 2];
        for h in self.samples.iter().filter(|h| h.d > 0.) {
            let glass = match h.paint[3] {
                32.25 => 1,
                33. | 34. | 35. | 38. | 39. | 40. | 41. | 42. => 0,
                _ => return None, // no fake profile for specialist glass, timber or emissive skins
            };
            let r = &mut owners.entry(h.owner).or_default()[glass];
            for (a, b) in r[..3].iter_mut().zip(h.paint) {
                *a += b;
            }
            r[3] += 1.;
            count[glass] += 1;
        }
        // Bare, unsupported, weakly associated or multiplanar surfaces retain
        // their stock material. Never turn the whole building into a pane.
        if count[0] + count[1] < SAMPLES / 2 || count[0] < 8 || count[1] < 8 || owners.len() > 2 {
            return None;
        }
        let mut out = [[0.; 4]; 6];
        for ((id, [mut fill, mut pane]), rows) in owners.into_iter().zip(out.chunks_exact_mut(3)) {
            let tile = &mesh.scenery[id];
            let [x, y, z] = tile.center.to_array();
            if tile.reach != NEAR
                || ![x, y, z, tile.radius].iter().all(|f| f.is_finite())
                || !(0. ..4096.).contains(&tile.radius)
            {
                return None;
            }
            rows[0] = [x, y, z, (tile.reach + tile.radius).powi(2)];
            for f in fill.iter_mut().chain(&mut pane) {
                *f /= SAMPLES as f32;
            }
            rows[1] = fill;
            rows[2] = pane;
        }
        Some(out)
    }
}

struct Block {
    ids: [u32; 8],
    center: [f32; 2],
    sides: [Side; 4],
}
impl Block {
    fn from_component(mesh: &Mesh, triangles: &[[u32; 3]]) -> Option<Self> {
        if triangles.len() != 12 {
            return None;
        }
        let mut ids: Vec<_> = triangles.iter().flatten().copied().collect();
        ids.sort_unstable();
        ids.dedup();
        let ids: [u32; 8] = ids.try_into().ok()?;
        let v = |id: u32| &mesh.vertices[id as usize];
        let first = v(ids[0]);
        if ids
            .iter()
            .any(|&i| !wall(v(i)) || v(i).paint != first.paint)
        {
            return None;
        }
        let p = ids.map(|i| v(i).p);
        let low = p.iter().map(|q| q[1]).fold(f32::INFINITY, f32::min);
        let high = p.iter().map(|q| q[1]).fold(f32::NEG_INFINITY, f32::max);
        let height = high - low;
        if !(3. ..350.).contains(&height) || p.iter().any(|q| q[1] != low && q[1] != high) {
            return None;
        }
        let center = [0, 2].map(|i| p.iter().map(|q| q[i]).sum::<f32>() * 0.125);
        let mut edges = Vec::<(u32, u32)>::new();
        for t in triangles {
            for j in 0..3 {
                let (a, b) = (t[j], t[(j + 1) % 3]);
                if v(a).p[1] == low && v(b).p[1] == low && v(t[(j + 2) % 3]).p[1] == high {
                    edges.push((a, b));
                }
            }
        }
        if edges.len() != 4 {
            return None;
        }
        let mut sides: [Option<Side>; 4] = std::array::from_fn(|_| None);
        let mut axis = [0.; 2];
        for (j, (a, b)) in edges.into_iter().enumerate() {
            let (mut o, mut r) = (v(a).p, v(b).p);
            let mut dx = r[0] - o[0];
            let mut dz = r[2] - o[2];
            if dz * (o[0] - center[0]) - dx * (o[2] - center[1]) < 0. {
                std::mem::swap(&mut o, &mut r);
                dx = -dx;
                dz = -dz;
            }
            let width = (dx * dx + dz * dz).sqrt();
            if !(2. ..200.).contains(&width)
                || [o, r].iter().any(|q| !p.contains(&[q[0], high, q[2]]))
            {
                return None;
            }
            let side = Side {
                origin: o,
                tangent: [dx / width, dz / width],
                width,
                height,
                samples: Box::new([Hit::default(); SAMPLES]),
            };
            let n = side.normal();
            if j == 0 {
                axis = n;
            }
            let nx = n[0] * axis[0] + n[1] * axis[1];
            let nz = -n[0] * axis[1] + n[1] * axis[0];
            let slot = if nx.abs() > 0.99999 {
                usize::from(nx < 0.)
            } else if nz.abs() > 0.99999 {
                2 + usize::from(nz < 0.)
            } else {
                return None;
            };
            if sides[slot].replace(side).is_some() {
                return None;
            }
        }
        let [a, b, c, d] = sides;
        Some(Self {
            ids,
            center,
            sides: [a?, b?, c?, d?],
        })
    }
}

// Gather only tagged ordinary shells. Shared vertices are assigned once for
// the connected component, so coverage never interpolates across unrelated IDs.
fn blocks(mesh: &Mesh) -> Option<Vec<Block>> {
    let mut edges = BTreeMap::<u32, Vec<usize>>::new();
    let mut tris = Vec::new();
    for tile in &mesh.scenery {
        if tile.reach <= NEAR {
            continue;
        }
        let ts = mesh
            .indices
            .get(tile.far.start as usize..tile.far.end as usize)?;
        if ts.len() % 3 != 0 {
            return None;
        }
        for tri in ts.chunks_exact(3) {
            let v = mesh.vertices.get(tri[0] as usize)?;
            if !wall(v) {
                continue;
            }
            let t = [tri[0], tri[1], tri[2]];
            for i in t {
                mesh.vertices.get(i as usize)?;
                edges.entry(i).or_default().push(tris.len());
            }
            tris.push(t);
        }
    }
    let mut visited = vec![false; tris.len()];
    let mut result = vec![];
    for i in 0..tris.len() {
        if visited[i] {
            continue;
        }
        let mut group = vec![];
        let mut pending = vec![i];
        while let Some(j) = pending.pop() {
            if std::mem::replace(&mut visited[j], true) {
                continue;
            }
            group.push(tris[j]);
            for v in tris[j] {
                if let Some(faces) = edges.remove(&v) {
                    pending.extend(faces);
                }
            }
        }
        if let Some(block) = Block::from_component(mesh, &group) {
            result.push(block);
        }
    }
    Some(result)
}

fn derive(mesh: &Mesh) -> Option<Vec<Block>> {
    let mut blocks = blocks(mesh)?;
    if blocks.is_empty() || blocks.len() > 4096 {
        return None;
    }
    let mut cells = BTreeMap::<(i32, i32), Vec<(usize, usize)>>::new();
    for (i, block) in blocks.iter().enumerate() {
        for (j, s) in block.sides.iter().enumerate() {
            let range = |k: usize, t: usize| {
                let a = s.origin[k];
                let b = a + s.tangent[t] * s.width;
                cell(a.min(b) - 2.)..=cell(a.max(b) + 2.)
            };
            for x in range(0, 0) {
                for z in range(2, 1) {
                    cells.entry((x, z)).or_default().push((i, j));
                }
            }
        }
    }
    for (id, tile) in mesh.scenery.iter().enumerate() {
        if tile.reach != NEAR {
            continue;
        }
        let ts = mesh
            .indices
            .get(tile.far.start as usize..tile.far.end as usize)?;
        if ts.len() % 3 != 0 {
            return None;
        }
        for tri in ts.chunks_exact(3) {
            let a = mesh.vertices.get(tri[0] as usize)?;
            if a.part != 3.5 || !(32. ..=49.).contains(&a.paint[3]) {
                continue;
            }
            let b = mesh.vertices.get(tri[1] as usize)?;
            let c = mesh.vertices.get(tri[2] as usize)?;
            if !valid(a) || !valid(b) || !valid(c) || a.paint != b.paint || a.paint != c.paint {
                continue;
            }
            let pts = [a.p, b.p, c.p];
            // A wall can straddle a bin boundary. Any repeated projection is
            // idempotent because a hit can only be replaced by a nearer one.
            let range = |k: usize| {
                cell(a.p[k].min(b.p[k]).min(c.p[k]))..=cell(a.p[k].max(b.p[k]).max(c.p[k]))
            };
            let (xs, zs) = (range(0), range(2));
            if xs.clone().count() > 8 || zs.clone().count() > 8 {
                continue;
            }
            for x in xs {
                for z in zs.clone() {
                    let Some(list) = cells.get(&(x, z)) else {
                        continue;
                    };
                    for &(i, j) in list {
                        let side = &mut blocks[i].sides[j];
                        if a.p[1].max(b.p[1]).max(c.p[1]) < side.origin[1]
                            || a.p[1].min(b.p[1]).min(c.p[1]) > side.origin[1] + side.height
                        {
                            continue;
                        }
                        side.project(pts, a.paint, id);
                    }
                }
            }
        }
    }
    Some(blocks)
}

#[derive(Default)]
pub(super) struct Profiles(Vec<Word>);
impl Profiles {
    pub(super) fn append(&self, mut tree: Vec<Word>) -> Vec<Word> {
        tree.extend_from_slice(&self.0);
        tree
    }
}
fn build(mesh: &mut Mesh) -> Option<Profiles> {
    let blocks = derive(mesh)?;
    let mut words = vec![];
    let mut edits = vec![];
    let mut faces = 0;
    for b in &blocks {
        let mut rows = [[0.; 4]; RECORDS];
        let n = b.sides[0].normal();
        rows[0] = [b.center[0], b.center[1], n[0], n[1]];
        let mut covered = 0;
        for (j, s) in b.sides.iter().enumerate() {
            let Some(data) = s.encode(mesh) else {
                continue;
            };
            rows[1 + j * 6..7 + j * 6].copy_from_slice(&data);
            covered += 1;
        }
        if covered == 0 {
            continue;
        }
        edits.push((b.ids, words.len()));
        words.extend(rows);
        faces += covered;
    }
    if words.is_empty() || words.len() >= 1 << 16 {
        return None;
    }
    #[cfg(all(test, target_os = "macos"))]
    eprintln!(
        "SKY261_A2 ordinary_boxes={} accepted_boxes={} matched_faces={} table_bytes={}",
        blocks.len(),
        edits.len(),
        faces,
        16 * words.len()
    );
    let _ = faces;
    // Every shade path needs the original paint (including the shared roof).
    // The vertex stage decodes this exact eighth-unit tag before interpolation.
    for (ids, base) in edits {
        let key = (words.len() - base) as f32;
        for i in ids {
            let v = &mut mesh.vertices[i as usize];
            v.paint[3] = -(TAG + 8. * key + v.paint[3]);
        }
    }
    Some(Profiles(words))
}

// Install on the fully prepared Dev shader, after city_bounds has validated
// its own source and grid. All patterns must match before any mesh edit.
fn shader(scene: &str, mode: Mode) -> Option<String> {
    if mode == Mode::Off {
        return None;
    }
    let mut source = scene.to_owned();
    let mut change = |old: &str, new: &str| -> Option<()> {
        if source.matches(old).count() != 1 {
            return None;
        }
        source = source.replacen(old, new, 1);
        Some(())
    };
    change(
        " let payload=v.c;",
        r#" var payload=v.c;
 var a2key=0.;
 if v.part==3.5 && v.c.w< -8192. {
    let code= -8192.-v.c.w;
    a2key=floor(code*.125);
    payload.w=code-8.*a2key;
 }"#,
    )?;
    change(
        "local,v.part,vec2f(ridge,0.)",
        "local,v.part,vec2f(ridge+a2key,0.)",
    )?;
    change(
        "fn district_paving(a:vec4f,p:vec3f,fp:f32,n:vec3f,light:f32)->vec3f{",
        "fn district_paving(a:vec4f,p:vec3f,fp:f32,n:vec3f,light:f32,a2key:f32)->vec3f{",
    )?;
    change(
        "district_paving(s.paint,p,footprint,n,light*vis)",
        "district_paving(s.paint,p,footprint,n,light*vis,s.occlusion.x)",
    )?;
    change(
        "   c=mix(c,masonry,select(.59,.31,k==5.));",
        r#"   c=mix(c,masonry,select(.59,.31,k==5.));
   let a2=a2_material(a2key,p,n);
   let cover=sat(a2.wall.w+a2.pane.w);
   let filmWeight=select(0.,cover,A2_FILM && a2.pane.w>0.);
   if a2.wall.w>0. {
      c=mix(c,a2.wall.rgb/a2.wall.w,cover);
   }
   if filmWeight>0. {
      let sourceRatio=a2.pane.w/cover;
      let scale=sqrt(sourceRatio/(4.*w.x*w.y));
      let targetWidth=min(w*scale,vec2f(.495));
      w=mix(w,targetWidth,cover);
   }"#,
    )?;
    change(
        "   }else if g.optics.x>.5 && mask>.025 && k!=3. {",
        r#"   }else if g.optics.x>.5 && mask>.025 && (k!=3. || filmWeight>0.) {
      let sourceTint=a2.pane.rgb/max(a2.pane.w,.0001);
      let coating=mix(coating,sourceTint,filmWeight);"#,
    )?;
    change(
        r#"      glass=mix(glass,film,select(.42,.69,k==1.||k==5.))+shade*lit*.54;
   }"#,
        r#"      let stock=mix(glass,film,select(.42,.69,k==1.||k==5.))+shade*lit*.54;
      // 32.25 is unframed glazing. Keep its actual daytime/dusk response
      // and preserve the separate night_scene occupancy and room lighting.
      let lampsOnPane=select(vec3f(0.),shade*lit*1.41,A2_LIT);
      glass=mix(select(stock,glass,k==3.),film+lampsOnPane,filmWeight);
   }"#,
    )?;
    source.push_str(&format!(
        "\nconst A2_FILM:bool={};\nconst A2_LIT:bool={};\n",
        mode != Mode::Finish,
        mode == Mode::Lit
    ));
    source.push_str(include_str!("a2_exterior.wgsl"));
    Some(source)
}

pub(super) fn prepare(city: &mut Mesh, scene: Cow<'static, str>) -> (Profiles, Cow<'static, str>) {
    let mode = if cfg!(target_os = "macos") && !cfg!(feature = "survey143") {
        parse(std::env::var("SKY261_A2").ok().as_deref())
    } else {
        Mode::Off
    };
    if mode == Mode::Off {
        return (Profiles::default(), scene);
    }
    if let Some(source) = shader(&scene, mode) {
        if let Some(profiles) = build(city) {
            return (profiles, source.into());
        }
    }
    #[cfg(all(test, target_os = "macos"))]
    eprintln!("SKY261_A2 {mode:?} incompatible source or mesh, using original");
    (Profiles::default(), scene)
}
