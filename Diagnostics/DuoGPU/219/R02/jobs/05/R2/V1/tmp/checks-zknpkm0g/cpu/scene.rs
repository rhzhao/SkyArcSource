
use super::{geometry::{self, Geometry}, Encoder, Range, Tile, Stats, Uniforms, View, Pipes};
pub(super) struct Scene { pub(super) city:Vec<Geometry>,pub(super) experiment218:Stats }
fn subset<'a>(
    m: &Geometry,
    e: &Encoder,
    tiles: &'a [Tile],
    mut visible: impl FnMut(&'a Tile) -> bool,
) {
    let mut ix: Range<u32> = 0..0;
    for t in tiles.iter().filter(|t| visible(t)) {
        if ix.end != t.far.start {
            m.draw(e, ix);
            ix = t.far.clone()
        } else {
            ix.end = t.far.end;
        }
    }
    m.draw(e, ix);
}

impl Scene {
    pub(super) fn draw(&mut self, u:Uniforms,e:&Encoder,map:bool,v:View) {
        let measured = true;
        let clip = [0u8;4];
        let detail = 1.;
        let visible=|_:&[u8;4],t:&Tile|t.visible;
        let range=|t:&Tile,_:f32|t.detail;
        let pipes=Pipes{facade:1};
        let town=&2;
        // V219 city begin
        use super::lab218::Arm;
        use geometry::v219::{Mode as CityMode, View as CityView};
        let mode219 = match super::lab218::arm() {
            Arm::VS => Some(CityMode::Split),
            Arm::VO => Some(CityMode::Observe),
            Arm::V => Some(CityMode::Cull),
            _ => None,
        };
        let requested219 = mode219.filter(|_| measured && !v.preview && !v.map && !map);
        // All-or-nothing before the first draw. An invalid late page
        // must not leave an earlier page culled or submitted twice.
        let plan219 = requested219.and_then(|mode| {
            if mode == CityMode::Cull && !geometry::v219::EDGE_ENABLED { return None; }
            let view = CityView::new(&u.vp, &u.origin)?;
            let mut any = false;
            for m in &self.city {
                if m.facade {
                    m.cuts219()?;
                    any = true;
                } else if m.generation219() != 0 {
                    return None;
                }
            }
            any.then_some((mode, view))
        });
        if let Some((mode, view)) = plan219 {
            let mut audit = geometry::v219::Frame::default();
            let stats = &mut self.experiment218;
            for (page, m) in self.city.iter().enumerate() {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                let selected = |t: &Tile| visible(&clip, t) && range(t, detail);
                if let Some(table) = m.cuts219() {
                    let c = table.submit(page, &m.scenery, mode, &view, selected, &mut audit, |ix| m.draw(e, ix));
                    stats.batches += c.batches;
                    stats.rejected += c.rejected;
                    stats.selected += c.selected;
                    stats.triangles += c.triangles;
                    if mode == CityMode::Cull {
                        continue;
                    }
                } else {
                    audit.check(page, m.main_index_bytes219(), 0, &m.scenery, selected, None);
                }
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
            if !audit.finish(mode, stats.batches, stats.rejected, stats.selected, stats.triangles) {
                stats.batches = 0;
            }
        } else {
            if let Some(mode) = requested219 {
                geometry::v219::Frame::default().finish(mode, 0, u32::MAX, 0, 0);
            }
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
        }
        if requested219.is_some() && self.experiment218.batches == 0 {
            // Impossible count pair. Empty coverage is not a VO proof.
            self.experiment218.rejected = u32::MAX;
        }
    }
}
