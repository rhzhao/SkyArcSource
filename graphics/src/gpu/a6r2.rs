//! SKY261_A6R2 in the renderer: one extra buffer and up to two pipelines.
//! Off by default. Main view and planar reflection only; shadows, rays, the
//! reflection grid and the source ranges stay as they are.
use super::{runs, w, Geometry, MirrorPipelines};
use crate::world::{
    a6r2_mesh::{self as far, Plan, Show},
    Mesh, Tile,
};

pub(super) struct Layer {
    geo: Geometry,
    links: Vec<far::Link>,
    plan: Plan,
    /// Bounds of the 2500 m ranges that have a twin.
    owned: std::collections::HashSet<[u32; 4]>,
    /// Source going out, twin coming in.
    blend: std::sync::OnceLock<[w::RenderPipeline; 2]>,
}
fn name(t: &Tile) -> [u32; 4] {
    [t.center.x, t.center.y, t.center.z, t.radius].map(f32::to_bits)
}
impl Layer {
    /// Built from the page about to be uploaded, before it is consumed.
    pub(super) fn new(d: &w::Device, city: &Mesh) -> Option<Self> {
        let plan = match far::plan(|n| std::env::var(n).ok()) {
            Ok(plan) => plan?,
            Err(why) => {
                eprintln!("SKY261_A6R2 off: {why}");
                return None;
            }
        };
        let clock = std::time::Instant::now();
        let Some(far::Twin { mesh, links }) = far::twin(city, plan, 4) else {
            eprintln!("SKY261_A6R2 off: no finite ranges on this page");
            return None;
        };
        let owned = links.iter().filter(|l| l.source.reach == far::START).map(|l| name(&l.source)).collect();
        eprintln!(
            "SKY261_A6R2 {plan:?}: {} ranges, {} vertices, {} triangles, {:.2} s",
            links.len(), mesh.vertices.len(), mesh.indices.len() / 3, clock.elapsed().as_secs_f32(),
        );
        Some(Self { geo: Geometry::upload(d, mesh), links, plan, owned, blend: Default::default() })
    }
    /// The page must still hold every source range with the same bounds.
    /// Another path may have cut it differently; then the twin has no partner.
    pub(super) fn fits(&self, city: &Geometry) -> bool {
        let there: std::collections::HashSet<_> =
            city.scenery.iter().map(|t| (name(t), t.reach.to_bits())).collect();
        let ok = self.links.iter().all(|l| there.contains(&(name(&l.source), l.source.reach.to_bits())));
        if !ok {
            eprintln!("SKY261_A6R2 off: the city ranges were changed");
        }
        ok
    }
    pub(super) fn soft(&self) -> bool {
        self.plan.soft
    }
    pub(super) fn set_blend(&self, pipes: [w::RenderPipeline; 2]) {
        let _ = self.blend.set(pipes);
    }
    /// The blend pass draws this range instead of the ordinary city loop.
    pub(super) fn blends(&self, t: &Tile, d: f32) -> bool {
        self.plan.soft
            && t.reach == far::START
            && far::source_shows(d, t.radius) != Show::Whole
            && self.owned.contains(&name(t))
    }
    /// `near`: the renderer's own test at the main view's ratio, unshadowed.
    pub(super) fn main(
        &self,
        p: &mut w::RenderPass,
        city: &Geometry,
        whole: &w::RenderPipeline,
        flat: &w::RenderPipeline,
        seen: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
        distance: impl Fn(&Tile) -> f32,
    ) -> u64 {
        let mut count = 0;
        let mut draw = |p: &mut w::RenderPass, tiles: &[Tile], accept: &dyn Fn(&Tile) -> bool| {
            runs(tiles, |t| accept(t), |ix| {
                count += ix.len() as u64;
                p.draw_indexed(ix, 0, 0..1)
            });
        };
        if self.plan.far {
            p.set_pipeline(whole);
            city.bind(p);
            draw(p, &city.scenery, &|t| t.reach == far::LAST && !near(t) && seen(t));
        }
        let link = |t: &Tile| &self.links[t.id].source;
        let blend = |t: &Tile| match self.blend.get() {
            Some(_) if link(t).reach == far::START => far::twin_shows(distance(t), t.radius),
            _ if far::takes_over(link(t), t, &near) => Show::Whole,
            _ => Show::No,
        };
        if let Some([out, into]) = self.blend.get() {
            p.set_pipeline(out);
            city.bind(p);
            draw(p, &city.scenery, &|t| {
                let d = distance(t);
                self.blends(t, d) && far::source_shows(d, t.radius) == Show::Blend && seen(t)
            });
            p.set_pipeline(into);
            self.geo.bind(p);
            draw(p, &self.geo.scenery, &|t| blend(t) == Show::Blend && near(t) && seen(t));
        }
        p.set_pipeline(flat);
        self.geo.bind(p);
        draw(p, &self.geo.scenery, &|t| blend(t) == Show::Whole && near(t) && seen(t));
        #[cfg(test)]
        if std::env::var_os("SKY261_A6R2_LOG").is_some() {
            eprintln!("SKY261_A6R2 frame: {} triangles", count / 3);
        }
        count
    }
    /// `near`: the renderer's own test at the reflection's ratio.
    pub(super) fn mirror(
        &self,
        p: &mut w::RenderPass,
        city: &Geometry,
        pipes: &MirrorPipelines,
        flat: Option<&MirrorPipelines>,
        seen: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
    ) {
        if !self.plan.mirror {
            return;
        }
        city.bind(p);
        pipes.draw_with(flat, p, &city.scenery, &city.above_water.scenery, &city.pure35, |t| {
            t.reach == far::LAST && !near(t) && seen(t)
        });
        self.geo.bind(p);
        pipes.draw_with(flat, p, &self.geo.scenery, &self.geo.above_water.scenery, &self.geo.pure35, |t| {
            let l = &self.links[t.id];
            far::takes_over(&l.source, &l.mirror, &near) && seen(t)
        });
    }
}
