use super::*;
#[path = "v219.rs"]
pub(super) mod v219;

pub(super) struct Geometry {
    pub v: Buffer,
    i: Buffer,
    index_type: MTLIndexType,
    /// Records from `glass_start` to the end: the tree instances of a near tile.
    tail: u32,
    pub len: u32,
    pub cut: u32,
    pub glass_start: u32,
    pub casters: Range<u32>,
    pub tiles: Vec<Tile>,
    pub scenery: Vec<Tile>,
    pub above_water: MirrorFlags,
    pub facade: bool,
    // Owned by the same immutable GPU upload. No detached or reusable cache.
    generation219: u64,
    cuts219: Option<Box<([usize; 2], v219::Page)>>,
}
impl Geometry {
    pub fn upload(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false)
    }
    pub fn district(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        let compact = FacadeVertex::supports(&m);
        Self::page(d, m, compact)
    }
    fn page(d: &DeviceRef, m: Mesh, facade: bool) -> Result<Self, String> {
        let count = m.vertices.len();
        use super::lab218::Arm;
        let split219 = facade && matches!(super::lab218::arm(), Arm::VS | Arm::VO | Arm::V);
        let generation219 = if split219 { v219::next_generation() } else { 0 };
        // On a short page with odd parent starts the original u32 stream
        // is already suitable for every parent and every child draw.
        let short219 = count <= 65536
            && !(split219 && m.scenery.iter().any(|t| t.far.start % 2 != 0));
        let above_water = MirrorFlags::new(&m, facade);
        let cuts219 = if split219 {
            v219::Page::build(&m.vertices, &m.indices, &m.scenery, generation219, short219, |x,z| {
                sky_world::kovik::stage(f64::from(x), f64::from(z)).unwrap_or(0.).max(0.) as f32 + 1.
            })
        } else {
            None
        };
        let v = if facade {
            pack(d, &m.vertices, FacadeVertex::encode)?
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            pack(d, &m.vertices, SurveyVertex::quantize)?
        } else {
            store(d, &m.vertices)?
        };
        drop(m.vertices);
        let (i, index_type) = if short219 {
            (pack(d, &m.indices, |&i| i as u16)?, MTLIndexType::UInt16)
        } else {
            (store(d, &m.indices)?, MTLIndexType::UInt32)
        };
        let cuts219 = cuts219.map(|table| {
            Box::new(([v.contents() as usize, i.contents() as usize], table))
        });
        Ok(Self {
            v,
            i,
            index_type,
            tail: (count as u32).saturating_sub(m.glass_start),
            len: m.indices.len() as u32,
            cut: m.cut,
            glass_start: m.glass_start,
            casters: m.casters,
            tiles: m.tiles,
            scenery: m.scenery,
            above_water,
            facade,
            generation219,
            cuts219,
        })
    }
    pub(super) fn cuts219(&self) -> Option<&v219::Page> {
        let (buffers, table) = self.cuts219.as_deref()?;
        (self.facade
            && *buffers == [self.v.contents() as usize, self.i.contents() as usize]
            && !buffers.contains(&0)
            && table.matches(&self.scenery, self.len, self.generation219, self.index_bytes219(),
                             [self.v.length(), self.i.length()]))
            .then_some(table)
    }

    pub(super) fn index_bytes219(&self) -> u32 {
        match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        }
    }

    pub(super) fn generation219(&self) -> u64 {
        self.generation219
    }

    /// Invalidate before any future in-place editor writes any vertex,
    /// index or material. Only a fresh upload can enable culling again.
    #[allow(dead_code)]
    pub(super) fn invalidate219(&mut self) {
        self.generation219 = 0;
        self.cuts219 = None;
    }

    /// Optional VO replay. Identical page, uniform, parent and plane tests.
    #[allow(dead_code)]
    pub(super) fn visit219(
        &self,
        page: usize,
        vp: &[f32; 16],
        origin: &[f32; 4],
        selected: impl FnMut(&Tile) -> bool,
        emit: impl FnMut(Range<u32>, v219::Record),
    ) -> bool {
        if let (Some(table), Some(view)) = (self.cuts219(), v219::View::new(vp, origin)) {
            table.visit(page, &self.scenery, Some(&view), selected, emit);
            true
        } else {
            false
        }
    }

    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {
        if ix.is_empty() {
            return;
        }
        let width = match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
        );
    }
}
