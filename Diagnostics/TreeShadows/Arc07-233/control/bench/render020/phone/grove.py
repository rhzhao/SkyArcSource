"""Inject G (camera) and H (sun) tree batch tests after stream.apply.

The diagnostic driver owns Scene.isolation and includes it in LeafKey.
The baseline and other arms never scan stem buffers. A G/H cold frame
pays for lazy bounds, which leave with the owning streamed geometry.
"""
from pathlib import Path


MARK = "// grove020: contiguous tree batches"

RUST = r"""
// grove020: contiguous tree batches
const GROVE_BATCH: u32 = 64;

struct GroveBox {
    center: Vec3,
    extent: Vec3,
}

impl Geometry {
    fn grove_bounds(&self) -> &[GroveBox] {
        self.grove_boxes.get_or_init(|| {
            let first = self.glass_start as usize;
            let count = first + self.tail as usize;
            let base = self.v.contents().cast::<Vertex>();
            if base.is_null()
                || !base.is_aligned()
                || count as u64 * STRIDE != self.v.length()
                || !self.tiles.is_empty()
                || !self.scenery.is_empty()
            {
                return Box::default();
            }
            // SAFETY: streamed detail pages use store(&m.vertices) in a
            // shared buffer, never a packed survey format. Vertex is Pod.
            // Its size, alignment and full byte count are checked above.
            // This Geometry owns the immutable buffer throughout this read.
            let records = unsafe { std::slice::from_raw_parts(base, count) };
            let chunks = records[first..].chunks(GROVE_BATCH as usize);
            let mut bounds = Vec::with_capacity(chunks.len());
            for chunk in chunks {
                let mut lo = Vec3::splat(f32::INFINITY);
                let mut hi = Vec3::splat(f32::NEG_INFINITY);
                for v in chunk {
                    let root = Vec3::from(v.p);
                    let [height, radius, _] = v.n;
                    if !root.is_finite() || !(0.0..=128.).contains(&height)
                        || !(0.0..=128.).contains(&radius) || v.part != 2.
                    {
                        return Box::default();
                    }
                    // Rotated overhead square reaches sqrt(2)*r. The two
                    // inclined boughs fit inside (.89 + .14)*r. Both shaders
                    // keep Y between the root and the tip. Wind is per draw.
                    let side = Vec3::new(1.5 * radius, 0., 1.5 * radius);
                    lo = lo.min(root - side);
                    hi = hi.max(root + side + Vec3::Y * height);
                }
                bounds.push(GroveBox {
                    center: (lo + hi) * 0.5,
                    // Two metres for world-coordinate rounding, raster edges
                    // and differences in normalization of the sunlight axes.
                    extent: (hi - lo) * 0.5 + Vec3::splat(2.),
                });
            }
            bounds.into_boxed_slice()
        })
    }

    fn grove_runs(
        &self,
        enc: &RenderCommandEncoderRef,
        vertices: Range<u32>,
        count: u32,
        outside: impl Fn(&GroveBox) -> bool,
    ) {
        if count == 0 {
            return;
        }
        let draw = |start: u32, end: u32| {
            if start < end {
                // Keep vertex_index unchanged. Neither shader reads
                // instance_index, so the buffer offset selects the exact run.
                let offset = u64::from(self.glass_start + start) * STRIDE;
                enc.set_vertex_buffer(0, Some(&self.v), offset);
                enc.draw_primitives_instanced(
                    MTLPrimitiveType::Triangle,
                    u64::from(vertices.start),
                    vertices.len() as u64,
                    u64::from(end - start),
                );
            }
        };
        let mut start = 0;
        // Empty bounds (unsupported layout) leave the whole draw intact.
        // A partial final batch uses the full box but only its original prefix.
        for (i, b) in self.grove_bounds().iter().take(count.div_ceil(GROVE_BATCH) as usize).enumerate() {
            if outside(b) {
                let first = i as u32 * GROVE_BATCH;
                draw(start, first);
                start = first + GROVE_BATCH;
            }
        }
        draw(start, count);
    }

    pub(super) fn grove_camera(
        &self,
        enc: &RenderCommandEncoderRef,
        tile: &Tile,
        eye: Vec3,
        sides: &[glam::Vec4; 4],
        origin: Vec3,
        weather: f32,
    ) {
        let (vertices, instances) = world::grove::ranges(
            self.tail, self.casters.clone(), tile.center - eye, tile.radius,
        );
        if instances.start != 0 || !origin.is_finite() || !weather.is_finite()
            || sides.iter().any(|p| !p.is_finite())
        {
            return self.grove(enc, tile, eye);
        }
        // grove_vs: |wind| <= 1.37*(1+.66*|weather|), tip <= 1,
        // flex <= .28*|wind| and its Z multiplier is at most .34.
        let flex = 0.4 * (1. + 0.66 * weather.abs());
        let swing = Vec3::new(flex, 0., flex * 0.35);
        self.grove_runs(enc, vertices, instances.end, |b| {
            let center = (b.center - origin).extend(1.);
            let extent = b.extent + swing;
            sides.iter().any(|p| p.dot(center) < -p.truncate().abs().dot(extent))
        });
    }

    pub(super) fn grove_sun(
        &self,
        enc: &RenderCommandEncoderRef,
        sun: Vec3,
        center: [f32; 4],
    ) {
        let right = sun.cross(Vec3::Y);
        let origin = Vec3::from_slice(&center);
        if !origin.is_finite() || !(0.99..1.01).contains(&sun.length_squared())
            || right.length_squared() < 1e-4
        {
            return self.shadow_grove(enc);
        }
        // Match leaf_space exactly, including its snapped world-space center.
        // leaf_vs uses no camera-dependent thinning or wind. Offscreen trees
        // can still shadow a receiver so never apply camera planes here.
        let right = right.normalize();
        let up = right.cross(sun);
        self.grove_runs(enc, 0..12, self.tail, |b| {
            let misses = |axis: Vec3, mid: f32, half: f32| {
                (axis.dot(b.center) - mid).abs() > half + axis.abs().dot(b.extent)
            };
            misses(right, origin.x, 768.)
                || misses(up, origin.y, 768.)
                || misses(sun, origin.z, 2048.)
        });
    }
}
"""


def _once(src: str, anchor: str, replacement: str) -> str:
    if src.count(anchor) != 1:
        raise ValueError(f"grove020 expected one occurrence of {anchor!r}")
    return src.replace(anchor, replacement)


def apply(a: Path) -> None:
    a = Path(a).resolve()
    if a.parts[-3:] != ("graphics", "src", "apple") or a == (
        Path(__file__).resolve().parents[3] / "graphics/src/apple"
    ).resolve():
        raise ValueError(f"grove020 requires a diagnostic clone, got {a}")
    geo, scene = a / "geometry.rs", a / "scene.rs"
    g, s = geo.read_text(), scene.read_text()
    if MARK in g and MARK in s:
        return
    if MARK in g or MARK in s or "TELEMETRY(render020-04)" not in g:
        raise ValueError("grove020 requires a complete stream.apply patch")
    g = _once(g, "    tail: u32,\n",
              "    tail: u32,\n    grove_boxes: std::sync::OnceLock<Box<[GroveBox]>>,\n")
    anchor = "            tail: (count as u32).saturating_sub(m.glass_start),\n"
    g = _once(g, anchor, anchor + "            grove_boxes: std::sync::OnceLock::new(),\n")
    g = _once(g, "pub(super) struct Geometry {", RUST + "\npub(super) struct Geometry {")
    s = _once(s, "m.grove(e, tile, absolute);", MARK + """
            if self.isolation == b'G' {
                m.grove_camera(e, tile, absolute, &clip, s.p, u.climate[0]);
            } else {
                m.grove(e, tile, absolute);
            }""")
    s = _once(s, "self.stream.active[&tile.id].shadow_grove(e);", """if self.isolation == b'H' {
                            self.stream.active[&tile.id].grove_sun(
                                e, Vec3::from_slice(&u.sun), u.leaf_center,
                            );
                        } else {
                            self.stream.active[&tile.id].shadow_grove(e);
                        }""")
    geo.write_text(g)
    scene.write_text(s)
