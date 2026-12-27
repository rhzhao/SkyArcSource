//! Dev 294 Solid extraction runs only in the macOS offline packer. Page
//! inputs and every vertex number must come from the same final K14 Pack.
//! The tracker itself is the frozen Dev implementation, including the
//! complete DAG ancestry check for synthetic vertices.
use super::{FacadeVertex, Tile, MAGIC, MAX_VERTICES, OWNERS, PAGES, REACH};
use crate::world::Mesh;
use glam::Vec3;

#[allow(dead_code)]
mod ownership {
    include!("../../gpu/a3t_owner.rs");
}
use ownership::Tracker;
#[path = "trim.rs"]
mod trim;

const FULL: f32 = 3200.;

pub(crate) struct Bake {
    tracker: Option<Tracker>,
    pages: usize,
    bases: [usize; 2],
    v: Vec<FacadeVertex>,
    spans: Vec<Tile>,
    external: Vec<FacadeVertex>,
    other: Vec<Tile>,
    trim: trim::Source,
    neighbors: trim::Source,
    sources: Vec<Tile>,
}
impl Default for Bake {
    fn default() -> Self {
        Self {
            tracker: Some(Tracker::with_ancestry(true)),
            pages: 0,
            bases: [0; 2],
            v: Vec::new(),
            spans: Vec::new(),
            external: Vec::new(),
            other: Vec::new(),
            trim: trim::Source::default(),
            neighbors: trim::Source::default(),
            sources: Vec::new(),
        }
    }
}
impl Bake {
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn page(
        &mut self,
        page: usize,
        owner: usize,
        base: usize,
        m: &Mesh,
        vertices: &[u8],
        indices: &[u32],
        original: &[u32],
        clusters: impl Iterator<Item = (u32, u32, [f32; 4], f32, [f32; 4], f32)>,
    ) -> Result<(), String> {
        let group = self.pages / (PAGES / OWNERS.len());
        if page != self.pages + 1
            || OWNERS.get(group) != Some(&owner)
            || self.bases[group] != base
            || vertices.is_empty()
            || vertices.len() % 24 != 0
        {
            self.tracker = None;
            return Err(format!(
                "A3T page {page}: inconsistent K14 batch or vertex extent"
            ));
        }
        Tracker::capture_dag(
            &mut self.tracker,
            page,
            owner,
            base,
            m,
            vertices,
            indices,
            Some(original),
            clusters,
        );
        if self.tracker.is_none() {
            return Err(format!(
                "A3T page {page}: invalid K14 glass ancestry or source mapping"
            ));
        }
        if self.add(m).is_none() {
            self.tracker = None;
            return Err(format!(
                "A3T page {page}: malformed source, bounds or trim budget"
            ));
        }
        self.bases[group] += vertices.len() / 24;
        self.pages += 1;
        Ok(())
    }

    // Frozen gpu/a3t.rs::Plan::add, ownership enabled, Mode::Solid only.
    fn add(&mut self, m: &Mesh) -> Option<()> {
        if !FacadeVertex::supports(m) {
            return None;
        }
        let mut remap = Vec::new();
        let first = self.v.len();
        let exterior = self.external.len();
        let mut used = Vec::new();
        for target in [true, false] {
            if !target && self.v.len() == first {
                break;
            }
            let (output, spans) = if target {
                (&mut self.v, &mut self.spans)
            } else {
                (&mut self.external, &mut self.other)
            };
            let mut end = 0;
            for t in &m.scenery {
                let r = t.far.clone();
                if r.start < end
                    || r.end < r.start
                    || r.end as usize > m.indices.len()
                    || r.start % 3 != 0
                    || r.end % 3 != 0
                {
                    return None;
                }
                end = r.end;
                if (t.reach == REACH) != target {
                    continue;
                }
                let begin = output.len();
                for ids in m.indices[r.start as usize..r.end as usize].chunks_exact(3) {
                    let a = m.vertices.get(ids[0] as usize)?;
                    if a.part != 3.5 || a.paint[3] != 37. || a.paint[0] <= 0.103 {
                        continue;
                    }
                    let points = [
                        a,
                        m.vertices.get(ids[1] as usize)?,
                        m.vertices.get(ids[2] as usize)?,
                    ];
                    if !points
                        .iter()
                        .all(|v| v.part == 3.5 && v.paint[3] == 37. && v.paint[0] > 0.103)
                    {
                        return None;
                    }
                    // Reuse the source sphere, never extrapolate invalid bounds.
                    if !t.center.is_finite()
                        || !(t.reach > 0.)
                        || !t.radius.is_finite()
                        || t.radius <= 0.
                        || output.len() + 3 > MAX_VERTICES
                    {
                        return None;
                    }
                    for v in points {
                        let d = Vec3::from(v.p).distance(t.center);
                        if !d.is_finite()
                            || d > t.radius
                            || (target && REACH + t.radius + d + 1. > FULL)
                            || !v.paint.iter().chain(v.n.iter()).all(|f| f.is_finite())
                        {
                            return None;
                        }
                        output.push(FacadeVertex::encode(v));
                    }
                }
                if begin != output.len() {
                    if target {
                        self.trim
                            .add(m, t, &output[begin..], &mut remap, &mut used)?;
                    }
                    spans.push(Tile {
                        center: t.center,
                        radius: t.radius,
                        reach: t.reach,
                        id: t.id,
                        far: begin as u32..output.len() as u32,
                    });
                }
            }
        }
        if first != self.v.len() {
            self.neighbors.neighbors(
                &mut self.sources,
                m,
                &self.v[first..],
                &self.external[exterior..],
                &used,
            )?;
        }
        if self.v.len() + self.external.len() > MAX_VERTICES {
            return None;
        }
        Some(())
    }
    pub(crate) fn finish(mut self) -> Result<Vec<u8>, String> {
        let tracker = self.tracker.ok_or("A3T failed page")?;
        if self.pages != PAGES
            || self.spans.is_empty()
            || !tracker.precise()
            || tracker.external() != self.external.len() / 3
        {
            return Err("A3T incomplete page set or exterior panes".into());
        }
        let masks = tracker
            .publish(self.pages, self.v.len() / 3, u32::MAX as u64)
            .ok_or("A3T missing validated district ownership")?;
        let mut out = MAGIC.to_vec();
        for (owner, vertices) in OWNERS.into_iter().zip(self.bases) {
            count(&mut out, vertices)?;
            if let Some(m) = masks.iter().find(|m| m.owner == owner) {
                count(&mut out, m.bits.len() - 1)?;
                out.extend_from_slice(bytemuck::cast_slice(&m.bits));
            } else {
                count(&mut out, 0)?;
            }
        }
        for t in &mut self.other {
            t.far.start += self.v.len() as u32;
            t.far.end += self.v.len() as u32;
        }
        self.v.append(&mut self.external);
        array(&mut out, &self.v)?;
        spans(&mut out, &self.spans, None)?;
        spans(&mut out, &self.other, None)?;
        for (src, tiles) in [(self.trim, &self.spans), (self.neighbors, &self.sources)] {
            if src.ranges.len() != tiles.len() {
                return Err("A3T missing support spans".into());
            }
            array(&mut out, &src.v)?;
            array(&mut out, &src.i)?;
            spans(&mut out, tiles, Some(&src.ranges))?;
        }
        // Validate the complete blob with the same parser as A1 before it
        // joins the publishable pair of K14 batches.
        super::Decoded::read(&out)?;
        Ok(out)
    }
}
fn count(out: &mut Vec<u8>, n: usize) -> Result<(), String> {
    out.extend_from_slice(
        &u32::try_from(n)
            .map_err(|_| "A3T count overflow")?
            .to_le_bytes(),
    );
    Ok(())
}
fn array<T: bytemuck::Pod>(out: &mut Vec<u8>, data: &[T]) -> Result<(), String> {
    count(out, data.len())?;
    out.extend_from_slice(bytemuck::cast_slice(data));
    Ok(())
}
fn spans(
    out: &mut Vec<u8>,
    tiles: &[Tile],
    ranges: Option<&[std::ops::Range<u32>]>,
) -> Result<(), String> {
    count(out, tiles.len())?;
    for (i, t) in tiles.iter().enumerate() {
        let r = ranges.map_or(&t.far, |rs| &rs[i]);
        for f in [t.center.x, t.center.y, t.center.z, t.radius, t.reach] {
            out.extend_from_slice(&f.to_le_bytes());
        }
        count(out, t.id)?;
        out.extend_from_slice(&r.start.to_le_bytes());
        out.extend_from_slice(&r.end.to_le_bytes());
    }
    Ok(())
}
