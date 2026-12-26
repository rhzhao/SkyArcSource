//! Arc07 Dev, main-view cards only. No provisional depth or duplicate tree pass.
use super::{array, stream, w, world, Geometry, Tile, TwilightPolicy, Vec3, Vertex};
use std::{borrow::Cow, ops::Range};

// The original vertex shader uses i%6 for the corners, [6,12) for plan,
// [12,24) for boughs and >=18 for the last bough. Reusing 0,2 within
// each card therefore keeps the six original corners *in the same order*.
const CORNERS: [u16; 24] = [
    0, 1, 2, 0, 2, 5, 6, 7, 8, 6, 8, 11, 12, 13, 14, 12, 14, 17, 18, 19, 20, 18, 20, 23,
];
const STRIDE: u64 = std::mem::size_of::<Vertex>() as u64;

// Match the WGSL line terminators used by Naga 24. A comment separates
// tokens. Nested blocks cannot supply code to a declaration or an entry.
fn active_wgsl(source: &str) -> Option<String> {
    let mut input = source.chars().peekable();
    let mut depth = 0usize;
    let mut active = String::with_capacity(source.len());
    while let Some(c) = input.next() {
        match (c, input.peek().copied()) {
            ('/', Some('/')) if depth == 0 => {
                input.next();
                input.find(|c| matches!(c, '\u{a}'..='\u{d}' | '\u{85}' | '\u{2028}' | '\u{2029}'));
                active.push('\n');
            }
            ('/', Some('*')) => {
                if depth == 0 {
                    active.push(' ');
                }
                depth += 1;
                input.next();
            }
            ('*', Some('/')) if depth != 0 => {
                depth -= 1;
                input.next();
            }
            _ if depth == 0 => active.push(c),
            _ => {}
        }
    }
    (depth == 0).then_some(active)
}

fn parts(source: &str) -> Option<(&str, &str)> {
    const START: &str = "@vertex fn grove_vs(";
    const END: &str = "@fragment fn tree_fs(s:Surface)->@location(0) vec4f {";
    const AFTER: &str = "    let rgb=leaf.rgb/leaf.a;";
    let (_, rest) = source.split_once(START)?;
    let (vertices, rest) = rest.split_once(END)?;
    let (coverage, _) = rest.split_once(AFTER)?;
    // Reject a changed coverage contract before deriving an alternate entry.
    let (body, _) = rest.split_once("\n}")?;
    if body.matches("discard").count() != 1
        || source.matches(START).count() != 1
        || source.matches(END).count() != 1
    {
        return None;
    }
    if !vertices.contains("var uv=corner[i%6u];")
        || !coverage.ends_with("    if leaf.a<.415 {discard;}\n")
        || vertices.contains(START)
        || rest.contains(END)
    {
        return None;
    }
    Some((vertices, coverage))
}

// Require every use of vertex_index, not a byte-for-byte match of
// unrelated shading or wind code. Refuse any unrecognised use of i.
fn checked(source: &str) -> Option<String> {
    let active = active_wgsl(source)?;
    let (vs, _) = parts(&active)?;
    let compact: String = vs.chars().filter(|c| !c.is_ascii_whitespace()).collect();
    let valid=vs.split(|c:char| !(c.is_ascii_alphanumeric() || c=='_'))
        .filter(|w| *w=="i").count()==6 &&
    ["@builtin(vertex_index)i:u32", "letoverhead=i>=6u&&i<12u;", "letclose=i>=12u;",
     "letside=select(-1.,1.,i>=18u);", "varuv=corner[i%6u];",
     "letcorner=array<vec2f,6>(vec2f(-1.,0.),vec2f(1.,0.),vec2f(1.,1.),vec2f(-1.,0.),vec2f(1.,1.),vec2f(-1.,1.));"]
         .iter().all(|phrase|compact.matches(phrase).count()==1);
    valid.then_some(active)
}

pub(super) fn prepare(
    scene: &mut Cow<'_, str>,
    samples: u32,
    flight: bool,
    _policy: TwilightPolicy,
) -> Option<Prepared> {
    if !cfg!(all(target_os = "macos", feature = "dev", not(any(feature = "apple-native", feature = "survey143"))))
        || !flight || STRIDE != 44 || !matches!(samples, 1 | 4)
    {
        return None;
    }
    checked(scene)?;
    Some(Prepared)
}

pub(super) struct Prepared;
pub(super) struct Cards {
    index: w::Buffer,
}

impl Prepared {
    pub(super) fn build(self, d: &w::Device) -> Cards {
        Cards {
            index: array(d, "grove corners", &CORNERS, w::BufferUsages::INDEX),
        }
    }
}

// Primary-view instance count comes from the contiguous GPU tail.
// The solar index is separately filtered, built and invalidated.
fn tail(bytes: u64, ground: u32, tiers: &Range<u32>) -> Option<(u64, u32)> {
    let start = u64::from(ground) * STRIDE;
    let len = bytes.checked_sub(start)?;
    if len % STRIDE != 0 {
        return None;
    }
    let count = u32::try_from(len / STRIDE).ok()?;
    (tiers.start <= tiers.end && tiers.end <= count).then_some((start, count))
}

#[derive(Clone, Copy)]
struct Batch<'a> {
    buffer: &'a w::Buffer,
    offset: u64,
    vertices: u32,
    instances: u32,
}

impl Cards {
    // Validate all street and terrain submissions before recording the first command.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn draw(
        &self,
        p: &mut w::RenderPass<'_>,
        original: &w::RenderPipeline,
        street: u32,
        avenues: Option<&w::Buffer>,
        near: &[Option<(&Tile, &Geometry)>],
        origin: Vec3,
        eye: Vec3,
        sun: f32,
        bits: f32,
    ) -> bool {
        if !(sun.is_finite()
            && sun >= 0.
            && (0.0..16_777_216.).contains(&bits)
            && bits.fract() == 0.)
        {
            return false;
        }
        if near.len() > stream::SLOTS || !origin.is_finite() || !eye.is_finite() {
            return false;
        }
        let mut batches = [None; stream::SLOTS + 1];
        let mut n = 0;
        match avenues {
            Some(buffer) if buffer.size() == u64::from(street) * STRIDE && street > 0 => {
                batches[n] = Some(Batch {
                    buffer,
                    offset: 0,
                    vertices: 24,
                    instances: street,
                });
                n += 1;
            }
            None if street == 0 => (),
            _ => return false,
        }
        for entry in near {
            let Some((tile, m)) = *entry else {
                return false;
            };
            if !tile.center.is_finite() || !tile.radius.is_finite() || tile.radius < 0. {
                return false;
            }
            let Some((offset, count)) = tail(m.v.size(), m.glass_start, &m.casters) else {
                return false;
            };
            let (vertices, instances) = world::grove::ranges(
                count,
                m.casters.clone(),
                tile.center - origin - eye,
                tile.radius,
            );
            if instances.is_empty() {
                continue;
            }
            if vertices.start != 0
                || !matches!(vertices.end, 12 | 24)
                || instances.start != 0
                || instances.end > count
            {
                return false;
            }
            batches[n] = Some(Batch {
                buffer: &m.v,
                offset,
                vertices: vertices.end,
                instances: instances.end,
            });
            n += 1;
        }
        p.set_index_buffer(self.index.slice(..), w::IndexFormat::Uint16);
        p.set_pipeline(original);
        for b in batches[..n].iter().flatten() {
            p.set_vertex_buffer(0, b.buffer.slice(b.offset..));
            p.draw_indexed(0..b.vertices, 0, 0..b.instances);
        }
        true
    }
}
