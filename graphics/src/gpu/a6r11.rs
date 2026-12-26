//! SKY261_A6R11 in the renderer: one extra buffer and up to two pipelines.
//! Off by default. Main view and planar reflection only; shadows, rays, the
//! reflection grid and the source ranges stay as they are.
use super::{Geometry, MirrorPipelines, array, mixsets, runs, w};
use crate::world::{
    Mesh, Tile,
    a6r11_mesh::{self as far, Plan, Shape, Show, name},
    a6r11_switch,
};

pub(super) struct Layer {
    /// None for plans that only change how the city's own ranges end.
    geo: Option<Geometry>,
    links: Vec<far::Link>,
    /// `soft`: the ranges of the band, and the indices of what fades out.
    band: far::Band,
    rest: Option<w::Buffer>,
    plan: Plan,
    /// Indices of the page it was built from.
    city: u32,
    /// By city range: may the band draw it? Filled by `fits`.
    fades: Vec<bool>,
    /// Every fading range holds nothing but part 3.5.
    pure: bool,
    /// Source going out, twin coming in.
    blend: std::sync::OnceLock<[w::RenderPipeline; 2]>,
    #[cfg(test)]
    trace: Option<std::sync::Mutex<(u32, [String; 2])>>,
}
impl Layer {
    /// Built once from the page about to be uploaded, before it is consumed.
    /// Main view and reflection share the result.
    pub(super) fn new(d: &w::Device, city: &Mesh) -> Option<Self> {
        let vars = std::env::vars_os().map(|(n, v)| {
            (
                n.to_string_lossy().into_owned(),
                v.to_string_lossy().into_owned(),
            )
        });
        let plan = match a6r11_switch::plan(vars) {
            Ok(plan) => plan?,
            Err(why) => {
                eprintln!("SKY261_A6R11 off: {why}");
                return None;
            }
        };
        if a6r11_switch::fixed(include_str!("../gpu.rs")) {
            eprintln!("SKY261_A6R11 off: this tree has fixed daily paths");
            return None;
        }
        #[cfg(test)]
        let clock = std::time::Instant::now();
        let twin = far::twin(city, plan, 8);
        let len = city.indices.len() as u32;
        if twin.is_none() && plan.shape != Shape::Nothing {
            eprintln!("SKY261_A6R11 off: no finite ranges on this page");
            return None;
        }
        if twin.as_ref().is_some_and(|t| !far::band_fits(&plan, t)) {
            eprintln!(
                "SKY261_A6R11 off: a range ends inside the soft band, leave soft out or add far"
            );
            return None;
        }
        #[cfg(test)]
        let built = clock.elapsed().as_secs_f32();
        let (geo, links, mut band) = match twin {
            Some(far::Twin {
                mesh,
                links,
                band,
                stats: _s,
            }) => {
                #[cfg(test)]
                eprintln!(
                    "SKY261_A6R11 twin: {} ranges, {} vertices, {} triangles; walls {}, kept as source {} (curved {}, blocked {}); brought back {}",
                    links.len(),
                    mesh.vertices.len(),
                    mesh.indices.len() / 3,
                    _s.walls,
                    _s.kept_walls,
                    _s.curved,
                    _s.blocked,
                    _s.restored
                );
                (Some(Geometry::upload(d, mesh)), links, band)
            }
            None => (None, vec![], far::Band::default()),
        };
        let rest = std::mem::take(&mut band.rest);
        let rest = (!rest.is_empty()).then(|| {
            array(
                d,
                "SKY261_A6R11 fading faces",
                &rest,
                w::BufferUsages::INDEX,
            )
        });
        #[cfg(test)]
        eprintln!(
            "SKY261_A6R11 on: {plan:?}, build {built:.2} s, upload {:.2} s",
            clock.elapsed().as_secs_f32() - built
        );
        Some(Self {
            geo,
            links,
            band,
            rest,
            plan,
            city: len,
            fades: vec![],
            pure: false,
            blend: Default::default(),
            #[cfg(test)]
            trace: std::env::var("SKY261_A6R11_TRACE")
                .is_ok_and(|v| v == "1")
                .then(Default::default),
        })
    }
    /// The page must still hold every source range with the same bounds, at the
    /// same place among as many indices: `rest` points into its vertices.
    /// Another path may have cut it differently; then the twin has no partner.
    pub(super) fn fits(mut self, city: &Geometry) -> Option<Self> {
        let there: std::collections::HashSet<_> = city.scenery.iter().map(name).collect();
        // Both buffers are drawn with the survey pipelines: 28 bytes a vertex.
        let layout = !city.facade && self.geo.as_ref().is_none_or(|g| !g.facade);
        if !layout
            || city.len != self.city
            || city.pure35.len() != city.scenery.len()
            || !self.links.iter().all(|l| there.contains(&name(&l.source)))
        {
            eprintln!("SKY261_A6R11 off: the city ranges were changed");
            return None;
        }
        let twins: std::collections::HashSet<_> =
            self.links.iter().map(|l| name(&l.source)).collect();
        let fades = |t: &Tile| {
            self.plan.soft
                && t.reach == far::START
                && (self.plan.shape == Shape::Nothing || twins.contains(&name(t)))
        };
        self.fades = city.scenery.iter().map(fades).collect();
        self.pure = self.fades.iter().zip(&city.pure35).all(|(f, p)| !f || *p);
        Some(self)
    }
    pub(super) fn soft(&self) -> bool {
        self.plan.soft
    }
    /// Fragment entries of the band. `pages`: the module with a constant part
    /// exists, as it does by day.
    pub(super) fn entries(&self, pages: bool) -> [&'static str; 2] {
        if pages && self.pure {
            far::PAGE_ENTRIES
        } else {
            ["a6r11_out_fs", "a6r11_in_fs"]
        }
    }
    pub(super) fn set_blend(&self, pipes: [w::RenderPipeline; 2]) {
        let _ = self.blend.set(pipes);
    }
    /// The blend pass draws this range instead of the ordinary city loop.
    /// Other pages go through the same loop: only ranges of `city` count.
    pub(super) fn blends(&self, city: &Geometry, t: &Tile, d: f32) -> bool {
        self.plan.soft
            && t.reach == far::START
            && self.blend.get().is_some()
            && (t as *const Tile as usize)
                .checked_sub(city.scenery.as_ptr() as usize)
                .is_some_and(|at| self.fades.get(at / size_of::<Tile>()) == Some(&true))
            && far::source_shows(d, t.radius) != Show::Whole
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
        if !self.plan.main {
            return 0;
        }
        // Own 10 km ranges, faces fading out, rectangles coming in, whole twin.
        let mut count = [0u64; 4];
        if self.plan.far {
            p.set_pipeline(whole);
            city.bind(p);
            let mut bound = false;
            mixsets::runs(
                &city.scenery,
                &city.pure35,
                |t| t.reach == far::LAST && !near(t) && seen(t),
                |pure, ix| {
                    if pure != bound {
                        p.set_pipeline(if pure { flat } else { whole });
                        bound = pure;
                    }
                    count[0] += ix.len() as u64;
                    p.draw_indexed(ix, 0, 0..1)
                },
            );
        }
        let into = |t: &Tile| {
            far::hand_over(
                &self.plan,
                &self.links[t.id].source,
                Some(t),
                distance(t),
                &near,
            )[1]
        };
        if let Some([out, incoming]) = self.blend.get() {
            let fading = |t: &Tile| {
                !t.far.is_empty()
                    && far::source_shows(distance(t), t.radius) == Show::Blend
                    && seen(t)
            };
            p.set_pipeline(out);
            city.bind(p);
            if let Some(rest) = &self.rest {
                p.set_index_buffer(rest.slice(..), w::IndexFormat::Uint32);
                count[1] = send(p, &self.band.out, fading);
            } else if self.plan.shape == Shape::Nothing {
                count[1] = send(p, &city.scenery, |t| t.reach == far::START && fading(t));
            }
            if let Some(geo) = &self.geo {
                // Faces that both sides share: one opaque draw, no mask.
                geo.bind(p);
                p.set_pipeline(flat);
                count[3] = send(p, &self.band.still, fading);
                p.set_pipeline(incoming);
                count[2] = send(p, &self.band.into, fading);
            }
        }
        if let Some(geo) = &self.geo {
            p.set_pipeline(flat);
            geo.bind(p);
            count[3] += send(p, &geo.scenery, |t| into(t) == Show::Whole && seen(t));
        }
        #[cfg(test)]
        if let Some(trace) = &self.trace {
            // What the city loop did with the same ranges, by its own test.
            let state = |t: &Tile| {
                let d = distance(t);
                let source = if self.blends(city, t, d) {
                    far::source_shows(d, t.radius)
                } else if near(t) {
                    Show::Whole
                } else {
                    Show::No
                };
                let twin = self
                    .geo
                    .iter()
                    .flat_map(|g| &g.scenery)
                    .find(|g| name(&self.links[g.id].source) == name(t));
                [source, twin.map_or(Show::No, &into)]
            };
            let all: Vec<_> = city
                .scenery
                .iter()
                .filter(|t| t.reach == far::START || t.reach == far::NEXT)
                .map(state)
                .collect();
            let n = |f: &dyn Fn(&[Show; 2]) -> bool| all.iter().filter(|s| f(s)).count();
            let text = format!(
                "ranges: source {} band {} twin {} none {} double {} | triangles sent: 10km {} out {} in {} twin {}",
                n(&|s| *s == [Show::Whole, Show::No]),
                n(&|s| s.contains(&Show::Blend)),
                n(&|s| *s == [Show::No, Show::Whole]),
                n(&|s| *s == [Show::No; 2]),
                n(&|s| s.contains(&Show::Whole) && s[0] != Show::No && s[1] != Show::No),
                count[0] / 3,
                count[1] / 3,
                count[2] / 3,
                count[3] / 3,
            );
            say(&mut trace.lock().unwrap(), 0, text);
        }
        count.iter().sum()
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
        let own = |t: &Tile| far::reflects_last(&self.plan, t, &near) && seen(t);
        let twin = |t: &Tile| {
            let l = &self.links[t.id];
            far::takes_over(&l.source, &l.mirror, &near) && seen(t)
        };
        city.bind(p);
        pipes.draw_with(
            flat,
            p,
            &city.scenery,
            &city.above_water.scenery,
            &city.pure35,
            own,
        );
        if let Some(geo) = &self.geo {
            geo.bind(p);
            pipes.draw_with(
                flat,
                p,
                &geo.scenery,
                &geo.above_water.scenery,
                &geo.pure35,
                twin,
            );
        }
        #[cfg(test)]
        if let Some(trace) = &self.trace {
            let sum = |tiles: &[Tile], f: &dyn Fn(&Tile) -> bool| {
                tiles
                    .iter()
                    .filter(|t| f(t))
                    .map(|t| t.far.len() / 3)
                    .sum::<usize>()
            };
            let text = format!(
                "triangles sent: 10km {} twin {}",
                sum(&city.scenery, &own),
                self.geo.as_ref().map_or(0, |g| sum(&g.scenery, &twin))
            );
            say(&mut trace.lock().unwrap(), 1, text);
        }
    }
}
/// Draws the accepted ranges of the bound buffers; returns their indices.
fn send(p: &mut w::RenderPass, tiles: &[Tile], accept: impl Fn(&Tile) -> bool) -> u64 {
    let mut count = 0;
    runs(
        tiles,
        |t| accept(t),
        |ix| {
            count += ix.len() as u64;
            p.draw_indexed(ix, 0, 0..1)
        },
    );
    count
}
/// One line per change; the number counts main views.
#[cfg(test)]
fn say(state: &mut (u32, [String; 2]), which: usize, text: String) {
    if state.1[which] != text {
        eprintln!(
            "SKY261_A6R11 {} #{}: {text}",
            ["main", "mirror"][which],
            state.0
        );
        state.1[which] = text;
    }
    state.0 += u32::from(which == 0);
}
