//! Pin only hierarchy transitions that lose an ordered mixed-page source face.
//! Data is bound to the already verified Arc07 source + hierarchy revision.
//! The protected set is rebuilt per camera, before the ordinary group dispatch.
use super::{loader, rescue, Mesh};
use glam::{Vec3, Vec4};
use std::{
    ops::Range,
    sync::{Mutex, OnceLock},
};
use wgpu as w;

#[derive(Debug, Clone, Copy)]
pub(super) struct Choice {
    pub(super) revised: bool,
    pub(super) far: bool,
}
pub(super) fn choice() -> Result<Option<Choice>, String> {
    let choice = match std::env::var("SKY261_B_WINDOW").as_deref() {
        Ok("") | Ok("0") | Err(&std::env::VarError::NotPresent) => return Ok(None),
        Ok(v @ ("bounded" | "anchored" | "bounded-far" | "anchored-far")) => Choice {
            revised: v.starts_with("anchored"),
            far: v.ends_with("-far"),
        },
        _ => return Err("unknown SKY261_B_WINDOW".into()),
    };
    let mut blocked = Vec::new();
    for key in [
        "SKY261_WINDOW",
        "SKY261_HOUSE",
        "SKY261_A",
        "SKY261_A1",
        "SKY261_A2",
        "SKY261_A5",
        "SKY261_A6",
        "SKY261_A6R2",
        "SKY261_A6R3",
        "SKY261_D2",
        "SKY261_C_SURVEY",
        "SKY261_C",
        "SKY261_C4",
        "SKY261_C4_IO",
        "SKY261_C5",
        "SKY261_C6",
        "SKY261_C6_PAGE",
        "SKY261_C6_KEY",
    ] {
        let Ok(value) = std::env::var(key) else {
            continue;
        };
        let v = value.trim().to_ascii_lowercase();
        if matches!(v.as_str(), "" | "0" | "off" | "base" | "false") {
            continue;
        }
        let h = v.split(':').next().unwrap_or("");
        if key.starts_with("SKY261_C")
            && key != "SKY261_C_SURVEY"
            && !h.ends_with("_all")
            && !h.ends_with("-all")
            && !h.contains("survey")
            && h != "all"
        {
            continue;
        }
        blocked.push(format!("{key}={value}"));
    }
    if !std::env::var("SKY261_B").is_ok_and(|v| v == "1" || v.starts_with('g')) {
        blocked.push("requires SKY261_B=g…".to_owned());
    }
    for (key, want) in [
        ("SKY261_B_BASE", "1"),
        ("SKY261_B_GUARD", "1"),
        ("SKY261_B_MEMORY", "both"),
        ("SKY261_B_PACK", "1"),
    ] {
        if std::env::var(key).as_deref() != Ok(want) {
            blocked.push(format!("requires {key}={want}"));
        }
    }
    if !blocked.is_empty() {
        return Err(format!("window guard refused: {}", blocked.join(", ")));
    }
    Ok(Some(choice))
}

const PIN: loader::Digest = [
    234, 170, 251, 224, 31, 189, 90, 60, 199, 200, 212, 247, 216, 56, 54, 224, 12, 185, 175, 47,
    84, 193, 191, 109, 209, 106, 124, 236, 129, 190, 125, 6,
];
type Mask = [u32; 6];
struct Band {
    gate: Vec3,
    limit2: f32,
    tile: Vec3,
    radius: f32,
}
pub(super) struct Source {
    choice: Choice,
    bands: Vec<Band>,
    direct: Vec<(usize, Mask)>,
    bound: OnceLock<Bound>,
}
pub(super) struct Program {
    masks: Vec<Mask>,
}
struct Bound {
    program: Program,
    buffer: w::Buffer,
    start: u64,
    cache: Mutex<(Option<Mask>, Vec<u32>)>,
}
fn union(a: &mut Mask, b: Mask) {
    for (x, y) in a.iter_mut().zip(b) {
        *x |= y;
    }
}
impl Source {
    pub(super) fn read(m: &Mesh, span: Range<usize>, choice: Choice) -> Result<Self, String> {
        let (bytes, pin): (&[u8], u32) = if choice.revised {
            (include_bytes!("anchored.bin"), 0xf81c98ca)
        } else {
            (include_bytes!("bounded.bin"), 0x1d68d211)
        };
        Self::decode(m, span, choice, bytes, pin)
    }
    fn decode(
        m: &Mesh,
        span: Range<usize>,
        choice: Choice,
        bytes: &[u8],
        pin: u32,
    ) -> Result<Self, String> {
        let mut crc = flate2::Crc::new();
        crc.update(bytes);
        if loader::MANIFEST != PIN || bytes.len() % 4 != 0 || bytes.len() < 24 || crc.sum() != pin {
            return Err("window rule/source revision mismatch".into());
        }
        let words = bytes
            .chunks_exact(4)
            .map(|b| u32::from_le_bytes(b.try_into().unwrap()))
            .collect::<Vec<_>>();
        let (n, r) = (words[2] as usize, words[3] as usize);
        if words[0] != 1
            || words[1] != 55255
            || !(1..=192).contains(&n)
            || !(1..=55255).contains(&r)
            || words.len() != 6 + n * 6 + r * 7
        {
            return Err("bad window schedule extent".into());
        }
        let mut bands = Vec::with_capacity(n);
        for q in words[6..6 + n * 6].chunks_exact(6) {
            let i = q[0] as usize;
            let t = m.scenery.get(i).ok_or("window tile missing")?;
            let gate = Vec3::new(
                f32::from_bits(q[2]),
                f32::from_bits(q[3]),
                f32::from_bits(q[4]),
            );
            let limit2 = f32::from_bits(q[5]);
            if !span.contains(&i)
                || t.reach != 2500.
                || !gate.is_finite()
                || !(0.0..=25000000.).contains(&limit2)
                || t.center.distance(gate) + t.reach + t.radius + 0.1 >= limit2.sqrt()
            {
                return Err("window bound does not cover complete near tile".into());
            }
            bands.push(Band {
                gate,
                limit2,
                tile: t.center,
                radius: t.radius,
            });
        }
        let mut direct = Vec::with_capacity(r);
        for q in words[6 + n * 6..].chunks_exact(7) {
            let mask: Mask = q[1..].try_into().unwrap();
            if mask == [0; 6] || (n..192).any(|i| mask[i / 32] & (1 << (i % 32)) != 0) {
                return Err("window references unknown gate".into());
            }
            direct.push((q[0] as usize, mask));
        }
        Ok(Self {
            choice,
            bands,
            direct,
            bound: OnceLock::new(),
        })
    }
    pub(super) fn compile(&self, plan: &rescue::Plan) -> Result<Program, String> {
        if !plan.certified
            || plan.records.len() != 55255
            || !(3..=55257).contains(&plan.rules.len())
        {
            return Err("window rule topology mismatch".into());
        }
        let mut masks = vec![[0u32; 6]; plan.rules.len()];
        for &(witness, mask) in &self.direct {
            let rule = plan
                .records
                .get(witness)
                .ok_or("lost window witness")?
                .parent as usize;
            if rule < 2 {
                return Err("window witness has no parent rule".into());
            }
            union(masks.get_mut(rule).ok_or("window rule unavailable")?, mask);
        }
        let mut edges = Vec::new();
        for c in &plan.records {
            if c.own < 2 || c.parent < 2 {
                continue;
            }
            let (i, k) = (c.own as usize, c.parent as usize);
            if k >= masks.len() || i >= masks.len() || plan.rules[k][4] <= plan.rules[i][4] {
                return Err("window parent order violation".into());
            }
            edges.push((i, k));
        }
        edges.sort_unstable_by_key(|&(i, k)| (plan.rules[i][4].to_bits(), i, k));
        edges.dedup();
        for (i, k) in edges {
            let src = masks[i];
            union(&mut masks[k], src);
        }
        Ok(Program { masks })
    }
    pub(super) fn mask(&self, planes: [Vec4; 4], origin: Vec3, offset: Vec3, cutoff: f32) -> Mask {
        let mut mask = [0u32; 6];
        for (i, b) in self.bands.iter().enumerate() {
            let local = b.tile - origin;
            let d2 = (local - offset).length_squared();
            if d2 > (cutoff + b.radius).powi(2)
                || (self.choice.far && d2 <= (2500. + b.radius).powi(2))
            {
                continue;
            }
            let delta = if self.choice.revised {
                b.gate - origin - offset
            } else {
                b.gate - (origin + offset)
            };
            if delta.length_squared() <= b.limit2
                && planes.iter().all(|p| p.dot(local.extend(1.)) >= -b.radius)
            {
                mask[i / 32] |= 1 << (i % 32);
            }
        }
        mask
    }
    pub(super) fn publish(
        &self,
        plan: &rescue::Plan,
        offsets: &w::Buffer,
        start: u64,
    ) -> Result<(), String> {
        let program = self.compile(plan)?;
        let words = program.masks.len().div_ceil(32);
        if offsets.size() != start + words as u64 * 4 {
            return Err("window control tail extent mismatch".into());
        }
        let affected = program.masks.iter().filter(|&&m| m != [0; 6]).count();
        eprintln!(
            "[B windows] {:?}, {} bands, {affected}/{} protected rules, {} B control tail",
            self.choice,
            self.bands.len(),
            program.masks.len() - 2,
            words * 4
        );
        self.bound
            .set(Bound {
                program,
                buffer: offsets.clone(),
                start,
                cache: Mutex::new((None, vec![0u32; words])),
            })
            .map_err(|_| "window schedule already bound".to_owned())
    }
    pub(super) fn ready(&self) -> bool {
        self.bound.get().is_some()
    }
    pub(super) fn update(
        &self,
        queue: &w::Queue,
        planes: [Vec4; 4],
        origin: Vec3,
        offset: Vec3,
        cutoff: f32,
    ) {
        let b = self
            .bound
            .get()
            .expect("window schedule checked before publishing");
        let current = self.mask(planes, origin, offset, cutoff);
        let mut state = b.cache.lock().unwrap_or_else(|e| e.into_inner());
        if state.0 == Some(current) {
            return;
        }
        b.program.fill(current, &mut state.1);
        queue.write_buffer(&b.buffer, b.start, bytemuck::cast_slice(&state.1));
        state.0 = Some(current);
    }
}
impl Program {
    pub(super) fn fill(&self, mask: Mask, words: &mut [u32]) {
        words.fill(0);
        for (i, b) in self.masks.iter().enumerate().skip(2) {
            if b.iter().zip(mask).any(|(&a, z)| a & z != 0) {
                words[i / 32] |= 1 << (i % 32);
            }
        }
    }
}
