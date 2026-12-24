//! One versioned, metre-based layer shared by Studio, the renderer and contact.
use crate::world::{self, kit::models, Mesh};
use glam::{Vec2, Vec3};
use sky_world::{plan, relief};
use std::{
    collections::{HashMap, HashSet},
    sync::OnceLock,
};
mod layout;
mod preview;
mod sculpt;
const EDGE: f32 = 24576.;
const N: usize = relief::NODES;
const MAGIC: f32 = 49002.;
#[derive(Clone, Default, Debug)]
struct Layer {
    edits: world::buildings::Changes,
    focus: Vec2,
    nodes: HashMap<usize, f32>,
    lakes: HashMap<usize, f32>,
    links: Vec<usize>,
    lots: Vec<(Vec2, f32, usize)>,
    roads: Vec<Vec<Vec2>>,
}
fn key(x: i32, z: i32) -> usize {
    (z + 1536).clamp(0, 3072) as usize * N + (x + 1536).clamp(0, 3072) as usize
}
fn coord(i: usize) -> Vec2 {
    Vec2::new((i % N) as f32, (i / N) as f32) * 16. - Vec2::splat(EDGE)
}
fn stage(p: Vec2) -> f32 {
    sky_world::water(p.x as f64, p.y as f64) as f32
}
fn pos(p: Vec2, h: f32) -> Vec3 {
    Vec3::new(p.x, h, p.y)
}
fn point(a: &[f32]) -> Vec2 {
    Vec2::new(a[0], a[1])
}
fn valid(p: Vec2) -> bool {
    p.abs().max_element() <= EDGE
}
fn count(v: f32, max: usize) -> Option<usize> {
    (v >= 0. && v <= max as f32 && v.fract() == 0.).then_some(v as usize)
}
impl Layer {
    fn encode(&self) -> Vec<f32> {
        let mut out = vec![
            MAGIC,
            self.focus.x,
            self.focus.y,
            self.nodes.len() as f32,
            self.lots.len() as f32,
            self.roads.len() as f32,
        ];
        let mut nodes: Vec<_> = self.nodes.iter().collect();
        nodes.sort_by_key(|a| a.0);
        for (&i, &h) in nodes {
            out.extend([i as f32, h]);
        }
        for &(p, yaw, id) in &self.lots {
            out.extend([p.x, p.y, yaw, id as f32]);
        }
        for path in &self.roads {
            out.push(path.len() as f32);
            for p in path {
                out.extend(p.to_array())
            }
        }
        if !self.lakes.is_empty() || !self.links.is_empty() {
            out.extend([49003., self.lakes.len() as f32, self.links.len() as f32]);
            let mut water: Vec<_> = self.lakes.iter().collect();
            water.sort_by_key(|e| *e.0);
            for (&k, &h) in water {
                out.extend([k as f32, h]);
            }
            out.extend(self.links.iter().map(|&x| x as f32));
        }
        out
    }
    fn decode(a: &[f32]) -> Option<Self> {
        if a.len() < 6 || a[0] != MAGIC || !a.iter().all(|x| x.is_finite()) {
            return None;
        }
        let mut s = Self {
            focus: point(&a[1..]),
            ..Default::default()
        };
        if !valid(s.focus) {
            return None;
        }
        let mut i = 6;
        for _ in 0..count(a[3], 500000)? {
            let k = count(*a.get(i)?, N * N - 1)?;
            let y = *a.get(i + 1)?;
            if !(-510. ..=6000.).contains(&y) {
                return None;
            }
            s.nodes.insert(k, y);
            i += 2;
        }
        let mut vertices = 0;
        for _ in 0..count(a[4], 1600)? {
            let r = a.get(i..i + 4)?;
            let p = point(r);
            let id = count(r[3], models().len() - 1)?;
            if !valid(p) || r[2].abs() > 7. {
                return None;
            }
            vertices += models()[id].size();
            s.lots.push((p, r[2], id));
            i += 4;
        }
        let mut distance = 0.;
        for _ in 0..count(a[5], 2000)? {
            let n = count(*a.get(i)?, 10000)?;
            i += 1;
            if n < 2 {
                return None;
            }
            let road: Vec<_> = a.get(i..i + n * 2)?.chunks_exact(2).map(point).collect();
            if !road.iter().copied().all(valid) {
                return None;
            }
            for b in road.windows(2) {
                let d = b[1].distance(b[0]);
                if !(0.02..=1024.).contains(&d) {
                    return None;
                }
                distance += d;
                vertices += 24 * (d / 2.).ceil() as usize;
            }
            s.roads.push(road);
            i += n * 2;
        }
        if a.get(i) == Some(&49003.) {
            let wet = count(*a.get(i + 1)?, 200000)?;
            let links = count(*a.get(i + 2)?, s.roads.len())?;
            i += 3;
            for _ in 0..wet {
                let k = count(*a.get(i)?, N * N - 1)?;
                let h = *a.get(i + 1)?;
                if k % N == N - 1 || k / N == N - 1 || !(1.0..=5000.).contains(&h) {
                    return None;
                }
                s.lakes.insert(k, h);
                i += 2;
            }
            for _ in 0..links {
                s.links.push(count(*a.get(i)?, s.roads.len() - 1)?);
                i += 1;
            }
        }
        if a.get(i)==Some(&49006.) {
            let total=count(*a.get(i+1)?,6000)?;
            i+=2;
            for _ in 0..total {
                let r=a.get(i..i+16)?;
                let id=count(r[0],11600)? as u32;
                if !(1..=4044).contains(&id) && !(10000..10000+s.lots.len() as u32).contains(&id){return None;}
                let origin=Vec3::new(r[1],r[2],r[3]);
                let delta=Vec3::new(r[4],r[5],r[6]);
                if !valid(point(&[r[1]+r[4],r[3]+r[6]])) || origin.abs().max_element()>24576. || delta.abs().max_element()>5000. || r[7].abs()>7. || !(0.25..=3.).contains(&r[8]) {return None;}
                let finish=count(r[9],5)? as u8;
                let model=count(r[14],9)? as u32;
                let floors=count(r[15],60)? as u32;
                if floors<1 || r[12]<=0. || r[13]<=0. || (model!=0 && (!r[10..12].iter().all(|d|(6.0..=120.).contains(d)) || (model==7 && floors>6))){return None}
                if s.edits.insert(id,world::buildings::Change{origin,delta,angle:r[7],height:r[8],finish,size:Vec2::new(r[10],r[11]),scale:Vec2::new(r[12],r[13]),model,floors}).is_some(){return None;}
                i+=16;
            }
        }
        (i == a.len() && distance <= 100000. && vertices <= 1550000).then_some(s)
    }
    fn post(&self, i: usize) -> f32 {
        self.nodes
            .get(&i)
            .copied()
            .unwrap_or_else(|| relief::grid()[i])
    }
    fn bed(&self, p: Vec2) -> f32 {
        let q = p / 16.;
        let a = q.floor();
        let (x, z) = (a.x as i32, a.y as i32);
        let f = q - a;
        let at = |u, v| self.post(key(x + u, z + v));
        let (b, c) = (at(1, 0), at(0, 1));
        if f.x + f.y <= 1. {
            at(0, 0) * (1. - f.x - f.y) + b * f.x + c * f.y
        } else {
            at(1, 1) * (f.x + f.y - 1.) + b * (1. - f.y) + c * (1. - f.x)
        }
    }
    fn mesh(&self, m: &mut Mesh) {
        for (i,&(p, yaw, id)) in self.lots.iter().enumerate() {
            let owner=10000+i as u32;
            if building_change(owner).is_some_and(|c|c.hidden()){continue}
            let first=m.vertices.len();let shells=m.shells_len();
            let model = &models()[id];
            let y = self.bed(p);
            let axis = Vec2::from_angle(yaw);
            let mut floor = y;
            let mut bottom = y;
            for u in [-0.5, 0., 0.5] {
                for v in [-0.5, 0., 0.5] {
                    let bed = self.bed(p + axis * (model.w * u) + axis.perp() * (model.d * v));
                    floor = floor.max(bed);
                    bottom = bottom.min(bed);
                }
            }
            // Extend the stone foundation down to the lower side, even on old plans.
            if floor - bottom > 0.75 {
                let x = axis * (model.w * 0.51);
                let z = axis.perp() * (model.d * 0.51);
                let corners = [p - x - z, p + x - z, p + x + z, p - x + z];
                for i in 0..4 {
                    let (a, b) = (corners[i], corners[(i + 1) % 4]);
                    m.face(
                        [
                            pos(a, bottom - 1.),
                            pos(b, bottom - 1.),
                            pos(b, floor),
                            pos(a, floor),
                        ],
                        [0.22, 0.21, 0.18, 38.],
                        3.52,
                    );
                }
            }
            m.build_kit(pos(p, floor + 0.09), yaw, id, [model.w, model.d], None);
            m.mark(first,owner);
            m.adjust_shells(shells,owner);
            if id<40 {m.adjust_entry(owner);}
        }
        let mut ids:Vec<_>=self.edits.keys().copied().collect();
        ids.sort_unstable();
        for id in ids {
            let c=self.edits[&id];
            if c.model>0 && c.finish!=5 {m.rebuild_site(id,c);}
        }
        for (idx, path) in self.roads.iter().enumerate() {
            let mut last: Option<[Vec3; 7]> = None;
            for (j, b) in path.windows(2).enumerate() {
                let delta = b[1] - b[0];
                let n = (delta.length() / 2.).ceil() as usize;
                let tangent = |k: usize| {
                    (path[(k + 1).min(path.len() - 1)] - path[k.saturating_sub(1)])
                        .try_normalize()
                        .unwrap_or(delta.normalize())
                        .perp()
                };
                let (start, end) = (tangent(j), tangent(j + 1));
                for t in 0..=n {
                    if j > 0 && t == 0 {
                        continue;
                    }
                    let f = t as f32 / n as f32;
                    let p = b[0] + delta * f;
                    let side = start.lerp(end, f).try_normalize().unwrap_or(start);
                    let row = [4., 3.12, 1.56, 0., -1.56, -3.12, -4.].map(|u| {
                        let v = p + side * u;
                        pos(v, self.bed(v) + 0.244 + 0.021 * (idx % 5) as f32)
                    });
                    if let Some(old) = last {
                        for k in 0..6 {
                            m.face(
                                [old[k], row[k], row[k + 1], old[k + 1]],
                                if k > 0 && k < 5 {
                                    [0.063, 0.079, 0.087, 0.]
                                } else {
                                    [0.38, 0.348, 0.30, 0.]
                                },
                                3.5,
                            );
                        }
                    }
                    last = Some(row);
                }
            }
        }
    }
    fn cleared(&self) -> HashSet<(i32, i32)> {
        let mut set = HashSet::new();
        let mut add = |p: Vec2, r: f32| {
            let a = (p / 4.).round().as_ivec2();
            let n = (r / 4.).ceil() as i32;
            for i in -n..=n {
                for j in -n..=n {
                    if i * i + j * j <= n * n {
                        set.insert((a.x + i, a.y + j));
                    }
                }
            }
        };
        for (i,&(p, _, id)) in self.lots.iter().enumerate() {
            let e=self.edits.get(&(10000+i as u32));
            if e.is_some_and(|c|c.hidden()){continue}
            let p=e.map_or(p,|c|p+Vec2::new(c.delta.x,c.delta.z));
            let m = &models()[id];
            add(p, m.w.hypot(m.d) * 0.55 + 4.);
        }
        for c in self.edits.values().filter(|c|c.finish!=5) {
            add(Vec2::new(c.origin.x+c.delta.x,c.origin.z+c.delta.z),c.size.length().min(200.)*0.55+4.);
        }
        for r in &self.roads {
            for b in r.windows(2) {
                let n = (b[0].distance(b[1]) / 4.).ceil() as usize;
                for j in 0..=n {
                    add(b[0].lerp(b[1], j as f32 / n as f32), 7.)
                }
            }
        }
        set
    }
}
pub(crate) fn building_change(id:u32)->Option<world::buildings::Change>{
    FLIGHT.get()?.0.edits.get(&id).copied()
}
static FLIGHT: OnceLock<(Layer, String)> = OnceLock::new();
pub fn launch() -> Option<&'static str> {
    FLIGHT.get().map(|s| s.1.as_str())
}
pub(crate) fn lake_mesh(m: &mut Mesh) {
    if let Some((s, _)) = FLIGHT.get() {
        let start = m.indices.len();
        let mut keys: Vec<_> = s.lakes.keys().copied().collect();
        keys.sort_unstable();
        for k in keys {
            let h = s.lakes[&k];
            m.face(
                [k, k + N, k + N + 1, k + 1].map(|i| pos(coord(i), h)),
                [0.; 4],
                7.,
            );
        }
        if m.indices.len() > start {
            m.sector(start, None, 0.);
        }
    }
}
pub(crate) fn append(m: &mut Mesh) {
    if let Some((s, _)) = FLIGHT.get() {
        s.mesh(m);
    }
}
pub fn load(path: &str) -> Result<(), String> {
    let meta = std::fs::metadata(path).map_err(|e| e.to_string())?;
    if !meta.is_file() || meta.len() > 8_000_000 || meta.len() % 4 != 0 {
        return Err("bad layer size".into());
    }
    let bytes = std::fs::read(path).map_err(|e| e.to_string())?;
    let a: Vec<_> = bytes
        .chunks_exact(4)
        .map(|x| f32::from_le_bytes(x.try_into().unwrap()))
        .collect();
    let layer = Layer::decode(&a).ok_or("invalid Studio layer")?;
    if !plan::attach_studio(layer.nodes.clone(), layer.lakes.clone(), layer.cleared()) {
        return Err("survey already active".into());
    }
    relief::grid();
    let center = layer.focus;
    let floor = |p: Vec2| relief::floor(p.x as f64, p.y as f64) as f32;
    let mut best = None;
    for i in 0..24 {
        let dir = Vec2::from_angle(i as f32 * std::f32::consts::TAU / 24.);
        let from = center - dir * 880.;
        let end = center + dir * 620.;
        if !valid(from) || !valid(end) {
            continue;
        }
        let mut top = floor(center);
        for i in 0..=60 {
            top = top.max(floor(from.lerp(end, i as f32 / 60.)))
        }
        for c in layer.edits.values().filter(|c|c.finish!=5){
            let p=c.origin+c.delta;
            if layout::distance(Vec2::new(p.x,p.z),from,end)<100. {
                top=top.max(p.y+if c.model>0 {c.floors as f32*5.5+8.}else{140.*c.height});
            }
        }
        for &(p, _, id) in &layer.lots {
            if layout::distance(p, from, end) < 100. {
                top = top.max(floor(p) + models()[id].h);
            }
        }
        let score = top + floor(from) * 0.1;
        if best.map_or(true, |(v, _, _, _)| score < v) {
            best = Some((score, from, top, dir))
        }
    }
    let (_, p, top, dir) = best.ok_or("no flight corridor")?;
    let yaw = dir.x.atan2(-dir.y).to_degrees().rem_euclid(360.);
    let csv = format!(
        "skyarc-1,1,4800,{},{},{},{},142,0.30,0,1,0,1\n0,0,0,0,-,-",
        p.x,
        top + 180.,
        p.y,
        yaw
    );
    println!(
        "STUDIO lots={} routes={} posts={} focus={:?} start={:?}",
        layer.lots.len(),
        layer.roads.len(),
        layer.nodes.len(),
        center,
        p
    );
    FLIGHT
        .set((layer, csv))
        .map_err(|_| "duplicate layer".into())
}
