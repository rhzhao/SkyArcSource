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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Lighting {
    General,
    Direct,
    Sunset,
    Night,
}

impl Lighting {
    fn select(policy: TwilightPolicy) -> Self {
        match policy {
            TwilightPolicy::DevFlight(period) => {
                let look = period.look();
                if look.intensity > 0. {
                    Self::Direct
                } else if look.bits() & world::lighting::period::bits::PURPLE_SKY != 0 {
                    Self::Sunset
                } else {
                    Self::Night
                }
            }
            _ => Self::General,
        }
    }
    fn specialised(self) -> bool {
        matches!(self, Self::Sunset | Self::Night)
    }
    // Reject stale specialisation before binding anything. The public renderer
    // supports live period changes and always uses the complete original tree_fs.
    fn accepts(self, sun: f32, bits: f32) -> bool {
        if !(sun.is_finite()
            && sun >= 0.
            && (0.0..16_777_216.).contains(&bits)
            && bits.fract() == 0.)
        {
            return false;
        }
        let purple = bits as u32 & world::lighting::period::bits::PURPLE_SKY != 0;
        match self {
            Self::General => true,
            Self::Direct => sun > 0.,
            Self::Sunset => sun == 0. && purple,
            Self::Night => sun == 0. && !purple,
        }
    }
}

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

fn specialise(scene: &str, light: Lighting) -> Option<String> {
    const HEADER: &str = "@fragment fn tree_fs(s:Surface)->@location(0) vec4f {";
    if scene.contains("d1_ambient")
        || world::lighting::period::bits::PURPLE_SKY != 1
        || ![
            "const PERIOD_PURPLE_SKY=1u;",
            "fn period_has(bit:u32)->bool{return (u32(g.canopy_origin.w)&bit)!=0u;}",
            "fn sunset()->bool{return period_has(PERIOD_PURPLE_SKY);}",
            "fn at_night()->bool {return g.sun.w==0.&&!sunset();}",
            "fn no_direct_sun()->bool{return g.sun.w<=0.;}",
            "fn afterglow()->bool{return sunset()&&no_direct_sun();}",
        ]
        .iter()
        .all(|s| scene.matches(s).count() == 1)
    {
        return None;
    }
    let (_, rest) = scene.split_once(HEADER)?;
    let (body, _) = rest.split_once("\n}")?;
    let (common, rest) = body.split_once("    if at_night(){")?;
    let (night, rest) = rest.split_once("}\n    if afterglow(){")?;
    let (sunset, _) = rest.split_once("\n    }\n    let incidence=dot(n,g.sun.xyz);")?;
    let branch = match light {
        Lighting::Night
            if night.starts_with("return tonemap(fog(pigment*") && night.ends_with("s.p));") =>
        {
            night
        }
        Lighting::Sunset
            if sunset.ends_with("return tonemap(fog(colour*ambient*(.73+.41*h),s.p));") =>
        {
            sunset
        }
        _ => return None,
    };
    let mut code = format!(
        "\n@fragment fn d1_ambient(s:Surface)->@location(0) vec4f {{{common}{branch}\n}}\n"
    );
    for (local, declaration) in [
        ("d", "    let d=length(toward);\n"),
        ("pos", "    let pos=s.p+g.origin.xyz+(point-s.n)*scale;\n"),
        ("n", "    let n=normalize(point/scale);\n"),
    ] {
        if local == "n" && light == Lighting::Sunset {
            continue;
        }
        if !code.contains(declaration) {
            return None;
        }
        code = code.replacen(declaration, "", 1);
        // 's.n' reads a Surface field, unlike the dropped local.
        if code
            .replace("s.n", "")
            .split(|c: char| !(c.is_ascii_alphanumeric() || c == '_'))
            .any(|w| w == local)
        {
            return None;
        }
    }
    Some(code)
}

pub(super) fn prepare(
    scene: &mut Cow<'_, str>,
    samples: u32,
    flight: bool,
    policy: TwilightPolicy,
) -> Option<Prepared> {
    if !cfg!(all(target_os = "macos", feature = "dev", not(any(feature = "apple-native", feature = "survey143"))))
        || !flight || STRIDE != 44 || !matches!(samples, 1 | 4)
    {
        return None;
    }
    let active = checked(scene)?;
    let light = Lighting::select(policy);
    if light.specialised() {
        let code = specialise(&active, light)?;
        scene.to_mut().push_str(&code);
    }
    Some(Prepared(light))
}

pub(super) struct Prepared(Lighting);
pub(super) struct Cards {
    #[cfg(all(test, feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))))]
    d1_work: std::cell::Cell<Option<[u64; 3]>>,
    light: Lighting,
    index: w::Buffer,
    ambient: Option<w::RenderPipeline>,
}

impl Prepared {
    pub(super) fn build(self, d: &w::Device, make: impl FnOnce() -> w::RenderPipeline) -> Cards {
        Cards {
            #[cfg(all(test, feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))))]
            d1_work: std::cell::Cell::new(None),
            light: self.0,
            index: array(d, "grove corners", &CORNERS, w::BufferUsages::INDEX),
            ambient: self.0.specialised().then(make),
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
        if !self.light.accepts(sun, bits) {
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
        p.set_pipeline(self.ambient.as_ref().unwrap_or(original));
        #[cfg(all(test, feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))))]
        let mut issued = [0u64; 3];
        for b in batches[..n].iter().flatten() {
            p.set_vertex_buffer(0, b.buffer.slice(b.offset..));
            p.draw_indexed(0..b.vertices, 0, 0..b.instances);
            #[cfg(all(test, feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))))]
            {
                let k = if issued[0] == 0 && street > 0 {
                    assert_eq!((b.vertices, b.instances), (24, street));
                    0
                } else if b.vertices == 24 { 2 } else { 1 };
                issued[k] += u64::from(b.instances);
            }
        }
        #[cfg(all(test, feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))))]
        assert!(self.d1_work.replace(Some(issued)).is_none(), "stale tree receipt");
        true
    }
}

#[cfg(all(test, feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))))]
impl Cards {
    pub(super) fn r9_state(&self) -> (String, String, bool, bool) {
        ("Light".into(), format!("{:?}", self.light), true, self.ambient.is_some())
    }
}

#[cfg(all(test, feature = "dev", target_os = "macos", not(any(feature = "survey143", feature = "apple-native"))))]
impl Cards {
    pub(super) fn r11_confirm(&self, frame: usize) {
        let [street, wild12, wild24] = self.d1_work.take().expect("no indexed tree pass");
        assert_eq!(street, 5248, "street geometry changed");
        eprintln!("D1_INDEXED r11 frame={frame} street={street} wild12={wild12} wild24={wild24}");
    }
}
