//! Dev R2. Replace exactly one contiguous run of complete part-3.5 tiles.
//! Keep every other tile in its original relative draw order, including water,
//! moving boats and any non-facade detail embedded between facade runs.
use super::super::{mixsets, Geometry, Renderer, Tile};
use super::{base_loader, Draw, Frame, Mesh, Page, Scene};
use std::ops::Range;
use wgpu as w;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Mode {
    Off,
    Combined,
    Only,
}

impl Mode {
    pub(super) fn read() -> Self {
        match std::env::var("SKY261_B_BASE").as_deref() {
            Ok("1") => Self::Combined,
            Ok("only") => Self::Only,
            _ => Self::Off,
        }
    }
}

fn checked_span(mesh: &Mesh, mask: &[bool], leaves: u64) -> Result<Range<usize>, &'static str> {
    if mesh.scenery.len() != mask.len() || !mesh.tiles.is_empty() {
        return Err("base tile extent mismatch");
    }
    let start = mask
        .iter()
        .position(|&v| v)
        .ok_or("empty base replacement")?;
    let end = mask.iter().rposition(|&v| v).unwrap() + 1;
    if !mask[start..end].iter().all(|&v| v) {
        return Err("discontiguous base replacement");
    }
    let mut next = mesh.scenery[start].far.start;
    let first = next;
    for tile in &mesh.scenery[start..end] {
        let range = &tile.far;
        if range.is_empty()
            || range.start != next
            || range.end as usize > mesh.indices.len()
            || range.start % 3 != 0
            || range.end % 3 != 0
            || range.start < mesh.casters.start
            || range.end > mesh.casters.end
        {
            return Err("base tile range changed");
        }
        if !mesh.indices[range.start as usize..range.end as usize]
            .iter()
            .all(|&i| mesh.vertices.get(i as usize).is_some_and(|v| v.part == 3.5))
        {
            return Err("base tile contains a non-facade");
        }
        next = range.end;
    }
    if u64::from(next - first) != 3 * leaves
        || mesh.scenery[..start].iter().any(|t| t.far.end > first)
        || mesh.scenery[end..].iter().any(|t| t.far.start < next)
    {
        return Err("base selection overlaps its neighbours or has missing leaves");
    }
    Ok(start..end)
}

impl Scene {
    pub(super) fn load_base(&mut self, d: &w::Device, mesh: &Mesh) -> Result<(), String> {
        let (data, mask) = base_loader::load_base(mesh)?;
        let leaves = data
            .clusters
            .iter()
            .filter(|c| c.error == 0.)
            .map(|c| u64::from(c.count))
            .sum();
        let span = checked_span(mesh, &mask, leaves)?;
        let mut data = data;
        let motion = super::fade::Motion::load(d, 0, &mut data);
        let page = Page::upload(d, self.compute.as_ref(), data, true, motion)?;
        eprintln!("[B261] base {:?} tiles {span:?}, leaf triangles {leaves}, packed vertices {} B, index capacity {} B", self.base_mode, page.vertices.size(),page.output.size());
        self.base_span = Some(span);
        self.pages[0] = Some(page);
        Ok(())
    }
}

impl Frame<'_> {
    // True consumes the first frame slot and draws both untouched ranges.
    // False leaves draw_next responsible for exactly one original slot.
    pub(in super::super) fn draw_base(
        &mut self,
        pass: &mut w::RenderPass<'_>,
        page: &Geometry,
        renderer: &Renderer,
        visible: impl Fn(&Tile) -> bool,
        submitted: &mut u64,
    ) -> bool {
        let Some(span) = self.base_span.take() else {
            return false;
        };
        if page.facade
            || span.end > page.scenery.len()
            || page.pure35.len() != page.scenery.len()
            || !page.pure35[span.clone()].iter().all(|&v| v)
            || !matches!(
                self.draws.as_slice().first(),
                Some(Draw::Page(..) | Draw::Empty)
            )
        {
            if let Some(first) = self.draws.as_mut_slice().first_mut() {
                *first = Draw::Original;
            }
            return false;
        }
        let main = &renderer.city[0].main;
        let pure = renderer.city_pure35.as_ref().map_or(main, |p| &p.main);
        let mut original = |pass: &mut w::RenderPass<'_>, ix: Range<usize>| {
            if ix.is_empty() {
                return;
            }
            page.bind(pass);
            let mut active = None;
            mixsets::runs(
                &page.scenery[ix.clone()],
                &page.pure35[ix],
                &visible,
                |all_facades, range| {
                    if active != Some(all_facades) {
                        pass.set_pipeline(if all_facades { pure } else { main });
                        active = Some(all_facades);
                    }
                    *submitted += range.len() as u64;
                    pass.draw_indexed(range, 0, 0..1);
                },
            );
        };
        original(pass, 0..span.start);
        pass.set_pipeline(pure);
        let consumed = self.draw_next(pass);
        debug_assert!(consumed);
        original(pass, span.end..page.scenery.len());
        true
    }
}

#[cfg(all(test, target_os = "macos"))]
mod tests {
    use super::*;
    use crate::world::Vertex;

    fn mesh() -> Mesh {
        let mut m = Mesh::default();
        m.casters = 3..15;
        for i in 0..6 {
            m.vertices.push(Vertex {
                p: [0.; 3],
                n: [0., 1., 0.],
                paint: [0.; 4],
                part: if i == 0 || i == 5 { 7. } else { 3.5 },
            });
            m.indices.extend_from_slice(&[i, i, i]);
            m.scenery.push(Tile {
                center: glam::Vec3::ZERO,
                radius: 1.,
                reach: f32::INFINITY,
                id: i as usize,
                far: 3 * i..3 * i + 3,
            });
        }
        m
    }

    #[test]
    fn b261_base_replacement_is_one_complete_interval() {
        let m = mesh();
        let valid = [false, true, true, true, true, false];
        assert_eq!(checked_span(&m, &valid, 4), Ok(1..5));
        for mask in [
            [false; 6],
            [true; 6],
            [false, true, true, false, true, false],
            [false, true, false, true, true, false],
        ] {
            assert!(checked_span(&m, &mask, 4).is_err());
        }
        assert!(checked_span(&m, &valid, 3).is_err());
        assert!(checked_span(&m, &valid[..5], 4).is_err());
        let mut m = mesh();
        m.scenery[5].far.start = 12;
        assert!(checked_span(&m, &valid, 4).is_err());
        let mut m = mesh();
        m.vertices[2].part = 3.;
        assert!(checked_span(&m, &valid, 4).is_err());
        let mut m = mesh();
        m.scenery[2].far.start = 9;
        assert!(checked_span(&m, &valid, 4).is_err());
    }
}
