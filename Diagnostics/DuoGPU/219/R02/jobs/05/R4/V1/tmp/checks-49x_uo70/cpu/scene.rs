
use super::{geometry::{self, Geometry}, Encoder, Range, Tile, Stats, Uniforms, View, Pipes};
fn fixture_layout(page:usize,parents:usize,count:u32,width:u32,witness:u32,
    mode:geometry::v219::Mode)->bool {
    page < 23 && (page==0 || (parents>0 && count>0 && count%3==0)) &&
        matches!(width,2|4) && (width==witness || (width==2 && witness==4 && mode==geometry::v219::Mode::Observe))
}
pub(super) struct Scene { pub(super) city:Vec<Geometry>,pub(super) experiment218:Stats, pub(super) receipt219: Option<geometry::v219::Receipt>, pub(super) edges219: geometry::v219::Edges }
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
        use geometry::v219::{self, Mode as CityMode};
        let mode219 = match super::lab218::arm() {
            Arm::VS => Some(CityMode::Split),
            Arm::VO => Some(CityMode::Observe),
            Arm::V => Some(CityMode::Cull),
            _ => None,
        };
        let mut edges219 = false;
        if let Some(mode) = mode219.filter(|_| measured && !v.preview && !v.map && !map) {
            let cull = mode == CityMode::Cull;
            let mut audit = v219::Frame::default();
            let plan219 = (|| {
                if cull { self.edges219.begin()?; }
                if self.city.len() != v219::PAGES { return None; }
                let view = v219::View::new(&u.vp, &u.origin)?;
                let selected = |t: &Tile| visible(&clip, t) && range(t, detail);
                let mut counts = v219::Counts::default();
                let mut generations = [0u64; v219::PAGES];
                for (page, m) in self.city.iter().enumerate() {
                    let width = m.main_index_bytes219();
                    if !fixture_layout(page, m.scenery.len(), m.len, width, m.index_bytes219(), mode)
                        || m.facade != (page != 0) { return None; }
                    let generation = m.generation219();
                    if page == 0 {
                        if generation != 0 { return None; }
                        if !cull { audit.check(0, width, 0, &m.scenery, selected, None)?; }
                        continue;
                    }
                    let table = m.cuts219()?;
                    if generations[..page].contains(&generation) { return None; }
                    generations[page] = generation;
                    let c = if cull {
                        self.edges219.plan(page, table, &m.scenery, &view, selected)?
                    } else {
                        table.audit(page, &m.scenery, mode, &view, selected, &mut audit)?
                    };
                    counts.add(c)?;
                }
                let ok = if cull { self.edges219.complete(&counts) } else { audit.valid(&counts) };
                ok.then_some(counts)
            })();
            edges219 = cull && plan219.is_some();
            let counts = plan219.unwrap_or(v219::Counts { rejected: u32::MAX, ..Default::default() });
            let stats = &mut self.experiment218;
            stats.batches = counts.batches;
            stats.rejected = counts.rejected;
            stats.selected = counts.selected;
            stats.triangles = counts.triangles;
            if plan219.is_none() {
                if cull { self.edges219.reset(); }
                eprintln!("V1 plan rejected {mode:?}, original city retained, trial invalid");
            }
            if !cull && plan219.is_some() {
                self.receipt219 = Some(v219::Receipt::new(audit, counts, mode));
            }
        }
        // All pages, even the last one, must pass before the first city draw.
        // The original base survey always uses its own LOD and source buffer.
        if edges219 {
            let base = &self.city[0];
            e.set_render_pipeline_state(town);
            subset(base, e, &base.scenery, |t| visible(&clip, t) && range(t, detail));
            for (m, draws) in self.city[1..].iter().zip(self.edges219.pages()) {
                e.set_render_pipeline_state(&pipes.facade);
                for ix in draws { m.draw(e, ix.clone()); }
            }
        } else {
            for m in &self.city {
                e.set_render_pipeline_state(if m.facade { &pipes.facade } else { town });
                subset(m, e, &m.scenery, |t| visible(&clip, t) && range(t, detail));
            }
        }
    }
}
