//! A candidate-local ownership ledger. Keep the Metal references alive,
//! including the 22 original index streams used by mirror/depth/fallback.
//! No cross-scene lookup, pointer reuse, or per-frame revalidation.
use super::{Geometry, Mesh};
use crate::world::survey::{FACADE_STRIDE, SURVEY_STRIDE};
use metal::{Buffer, DeviceRef, MTLIndexType, MTLStorageMode};

struct Pair {
    vertices: Buffer,
    indices: Buffer,
    count: u32,
    kind: MTLIndexType,
}
impl Pair {
    fn capture(page: &Geometry) -> Self {
        let (v, i, kind) = page.source_pair();
        Self {
            vertices: v.clone(),
            indices: i.clone(),
            count: page.len,
            kind,
        }
    }
    fn matches(&self, d: &DeviceRef, page: &Geometry, owner: Option<&Buffer>) -> bool {
        let (v, i, kind) = page.source_pair();
        let width = match kind {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        let stride = if owner.is_some() {
            FACADE_STRIDE
        } else {
            SURVEY_STRIDE
        };
        page.facade == owner.is_some()
            && self.count != 0
            && self.count == page.len
            && self.kind == kind
            && std::ptr::eq(&*self.vertices, &**v)
            && std::ptr::eq(&*self.indices, &**i)
            && !std::ptr::eq(&**v, &**i)
            && v.length() > 0
            && v.length() % stride == 0
            && i.length() == u64::from(self.count) * width
            && [v, i]
                .into_iter()
                .all(|b| std::ptr::eq(b.device(), d) && b.storage_mode() == MTLStorageMode::Shared)
            && owner.map_or(true, |expected| {
                kind == MTLIndexType::UInt32 && std::ptr::eq(&**expected, &**v)
            })
    }
}

// Base and ground are uploaded by Scene after source verification. Pin
// their live source vectors, moved intact into Geometry, across this gap.
struct Survey {
    count: usize,
    bytes: u64,
    spans: usize,
    span_count: usize,
    casters: std::ops::Range<u32>,
    land: bool,
}
impl Survey {
    fn new(m: &Mesh, land: bool) -> Self {
        let spans = if land { &m.tiles } else { &m.scenery };
        Self {
            count: m.indices.len(),
            bytes: m.vertices.len() as u64 * SURVEY_STRIDE,
            spans: spans.as_ptr() as usize,
            span_count: spans.len(),
            casters: m.casters.clone(),
            land,
        }
    }
    fn matches(&self, p: &Geometry) -> bool {
        let spans = if self.land { &p.tiles } else { &p.scenery };
        // Rim::load validated exactly span_count + 1 offsets against this
        // source. Match its remaining static draw conditions now. The camera
        // and projection are intentionally checked at draw time only.
        !spans.is_empty()
            && self.span_count == spans.len()
            && self.casters == p.casters
            && (self.land || p.pure35.len() == self.span_count)
            && !p.facade
            && p.len as usize == self.count
            && p.v.length() == self.bytes
            && self.spans == spans.as_ptr() as usize
    }
}

#[derive(Default)]
pub(super) struct Owners {
    districts: Vec<Pair>,
    survey: Option<[Survey; 2]>,
    uploaded: Option<[Pair; 2]>,
}
impl Owners {
    pub(super) fn district(&mut self, p: &Geometry) {
        self.districts.push(Pair::capture(p));
    }
    pub(super) fn sources(&mut self, base: &Mesh, ground: &Mesh) {
        self.survey = Some([Survey::new(base, false), Survey::new(ground, true)]);
    }
    pub(super) fn stage(
        &mut self,
        d: &DeviceRef,
        owners: [&Buffer; 2],
        pages: &[Geometry],
        ground: &Geometry,
    ) -> Result<(), String> {
        if self.uploaded.is_some() || pages.len() != 23 {
            return Err("K22 partial or repeated source stage".into());
        }
        self.uploaded = Some([Pair::capture(&pages[0]), Pair::capture(ground)]);
        self.verify(d, owners, pages, ground)
    }
    pub(super) fn verify(
        &self,
        d: &DeviceRef,
        owners: [&Buffer; 2],
        pages: &[Geometry],
        ground: &Geometry,
    ) -> Result<(), String> {
        let survey = self.survey.as_ref().ok_or("K22 missing surveyed sources")?;
        let uploaded = self.uploaded.as_ref().ok_or("K22 unstaged sources")?;
        if sky_world::plan::studio_attached()
            || pages.len() != 23
            || self.districts.len() != 22
            || std::ptr::eq(&**owners[0], &**owners[1])
        {
            return Err("K22 stale or incomplete owner generation".into());
        }
        for (i, p) in [&pages[0], ground].into_iter().enumerate() {
            if !survey[i].matches(p) || !uploaded[i].matches(d, p, None) {
                return Err(format!("K22 stale survey source {}", [0, 99][i]));
            }
        }
        for (i, (pair, p)) in self.districts.iter().zip(&pages[1..]).enumerate() {
            if !pair.matches(d, p, Some(owners[i / 11])) {
                return Err(format!("K22 stale original pair {}", i + 1));
            }
        }
        // Only the eleven pages in each owner group may share a VBO.
        let mut seen = std::collections::HashSet::with_capacity(28);
        for v in owners
            .into_iter()
            .chain(uploaded.iter().map(|p| &p.vertices))
            .chain(self.districts.iter().chain(uploaded).map(|p| &p.indices))
        {
            if !seen.insert(std::ptr::from_ref(&**v)) {
                return Err("K22 aliased original stream".into());
            }
        }
        Ok(())
    }
}

#[cfg(all(test, target_os = "macos", not(feature = "a1-bake")))]
#[test]
#[ignore = "requires isolated Metal laboratory and the pinned D bundle"]
fn same_extent_is_not_same_generation() {
    objc::rc::autoreleasepool(|| {
        let d = metal::Device::system_default().unwrap();
        let super::Prepared {
            flight,
            base,
            mut pages,
            terrain,
            ..
        } = super::Prepared::load(&d, false, &Default::default()).unwrap();
        let mut city = flight.expect("requires a verified K22 pack");
        pages.insert(0, Geometry::city_base(&d, base).unwrap());
        let mut ground = Geometry::upload(&d, terrain).unwrap();
        assert!(city.verify_publish(&d, &pages, &ground).is_err());
        city.stage_sources(&d, &pages, &ground).unwrap();
        assert!(city.stage_sources(&d, &pages, &ground).is_err());
        city.verify_publish(&d, &pages, &ground).unwrap();
        assert!(city.verify_publish(&d, &pages[..22], &ground).is_err());
        pages.swap(1, 2);
        assert!(city.verify_publish(&d, &pages, &ground).is_err());
        pages.swap(1, 2);
        let original = std::mem::take(&mut pages[0].pure35);
        assert!(city.verify_publish(&d, &pages, &ground).is_err());
        pages[0].pure35 = original;
        let casters = pages[0].casters.clone();
        pages[0].casters.end ^= 1;
        assert!(city.verify_publish(&d, &pages, &ground).is_err());
        pages[0].casters = casters;
        let old = ground.v.clone();
        ground.v = crate::apple::render::shared(&d, old.length()).unwrap();
        assert!(city.verify_publish(&d, &pages, &ground).is_err());
        ground.v = old;
        city.verify_publish(&d, &pages, &ground).unwrap();
    })
}
