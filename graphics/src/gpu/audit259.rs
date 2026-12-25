//! Input fingerprints for gpu/duo259.rs. Mac Dev test builds only, off unless
//! S259_AUDIT=1.
//!
//! The hooks sit where `draw_scene` hands its data to the GPU, so the record is
//! what the shaders were given and not what the recorder meant to draw. They only
//! copy bytes. Hashing and writing happen in `row`, after the frame's timing.
//!
//! No fingerprint contains a frame number or the CSV time. The scene clock has a
//! column of its own, so a pose from another frame cannot pass as "same, but later".
use super::*;
use std::{
    cell::RefCell,
    env, fs,
    io::{BufWriter, Read, Write},
    path::Path,
};

const WORDS: usize = 188;
const _: () = assert!(std::mem::size_of::<Uniforms>() == 4 * WORDS);
const BASIS: u64 = 0xcbf2_9ce4_8422_2325;

/// FNV-1a, 64 bit. For accidental differences, not for hostile ones.
fn fnv(mut h: u64, bytes: &[u8]) -> u64 {
    for &b in bytes {
        h = (h ^ u64::from(b)).wrapping_mul(0x0000_0100_0000_01b3);
    }
    h
}

/// `Uniforms` by f32 index. Every word belongs to exactly one group.
/// check259.py holds the same table and recomputes the hashes from audit.bin.
type Spans = &'static [(usize, usize)];
const GROUPS: [(&str, Spans); 7] = [
    ("clock", &[(83, 84)]),
    // Matrices, eye, origin and target size.
    ("pose", &[(0, 48), (80, 83), (84, 88), (112, 114)]),
    // Surfaces, gear, engine, instruments, seat, vapour and session state.
    ("craft", &[(92, 112), (114, 120), (132, 168)]),
    // Weather level, wind, visibility, quality and cloud drift.
    ("weather", &[(168, 177)]),
    // Direction, intensity, light matrices, sky, eclipse, mirror, period bits.
    ("sun", &[(48, 80), (88, 92), (177, 180), (182, 184)]),
    // Centre of the crown shadow index. It depends on the flight so far.
    ("cache", &[(180, 182)]),
    // Runway tables. Hashed together with the uploaded materials.
    ("static", &[(120, 132), (184, 188)]),
];
fn digest(bytes: &[u8], spans: Spans, seed: u64) -> u64 {
    spans
        .iter()
        .fold(seed, |h, &(a, b)| fnv(h, &bytes[4 * a..4 * b]))
}

#[derive(Default)]
struct Shot {
    draws: u32,
    frame: Option<Uniforms>,
    period: u8,
    model: u8,
    fx: u8,
    crests: u32,
    instances: Vec<u8>,
    trails: Vec<u8>,
}
struct Load {
    label: String,
    bytes: usize,
    hash: u64,
}
thread_local! {
    static SHOT: RefCell<Option<Shot>> = const { RefCell::new(None) };
    static LOADS: RefCell<Option<Vec<Load>>> = const { RefCell::new(None) };
}

fn period_id(time: TimeOfDay) -> u8 {
    match time {
        TimeOfDay::Day => 0,
        TimeOfDay::Dusk => 1,
        TimeOfDay::Sunset => 2,
        TimeOfDay::Night => 3,
    }
}

/// Hook in `draw_scene`, right after the frame uniform is queued.
pub(super) fn frame(u: &Uniforms, trails: &[[f32; 12]], settings: &Settings, model: Model) {
    SHOT.with_borrow_mut(|shot| {
        let Some(shot) = shot else { return };
        shot.draws += 1;
        shot.frame = Some(*u);
        shot.period = period_id(settings.time_of_day);
        shot.model = match model {
            Model::Jet { arc49: false } => 7,
            Model::Jet { arc49: true } => 49,
            Model::Map | Model::Quad => 0,
        };
        shot.fx = settings.fx.into();
        shot.trails.clear();
        shot.trails.extend_from_slice(bytemuck::cast_slice(trails));
        shot.instances.clear();
        shot.crests = 0;
    });
}
/// Hook in `draw_scene`, after wake and surf instances are queued.
pub(super) fn instances(data: &[[f32; 12]], crests: usize) {
    SHOT.with_borrow_mut(|shot| {
        let Some(shot) = shot else { return };
        shot.instances.clear();
        shot.instances.extend_from_slice(bytemuck::cast_slice(data));
        shot.crests = crests as u32;
    });
}
/// Hook in the buffer and texture upload helpers. Listens only while a
/// renderer is being built, never to a terrain tile streamed in flight.
pub(super) fn upload(label: &str, bytes: &[u8]) {
    LOADS.with_borrow_mut(|loads| {
        if let Some(loads) = loads {
            loads.push(Load {
                label: label.replace([',', '"', '\n'], " "),
                bytes: bytes.len(),
                hash: fnv(BASIS, bytes),
            });
        }
    });
}

pub(super) fn enabled() -> bool {
    match env::var("S259_AUDIT").as_deref() {
        Ok("1") => true,
        Ok("0") | Err(env::VarError::NotPresent) => false,
        other => panic!("S259_AUDIT must be 0 or 1, got {other:?}"),
    }
}
/// audit.csv has one line per draw, in draw order. The first five columns repeat
/// frames.csv, so the two files join on equal keys and never on nearby times.
const COLUMNS: &str = "frame,t,leg,period,source_id,draws,drawn_period,drawn_model,drawn_fx,\
in_clock,in_pose,in_craft,in_weather,in_sun,in_cache,in_fx,in_scene,in_material";

/// Hook where the renderer hands final WGSL to wgpu, after every rewrite.
pub(super) fn shader(key: &str, text: &str) {
    upload(&format!("wgsl:{key}"), text.as_bytes());
}
/// Shader texts apart from materials, so that either may change alone.
fn split(loads: Vec<Load>) -> (Vec<(String, u64)>, Vec<Load>) {
    let (text, loads): (Vec<_>, Vec<_>) = loads.into_iter().partition(|l| l.label.starts_with("wgsl:"));
    (text.into_iter().map(|l| (l.label[5..].to_owned(), l.hash)).collect(), loads)
}
fn material(loads: &[Load]) -> u64 {
    loads.iter().fold(BASIS, |h, l| {
        let h = fnv(fnv(h, l.label.as_bytes()), &(l.bytes as u64).to_le_bytes());
        fnv(h, &l.hash.to_le_bytes())
    })
}
fn file_hash(path: &Path) -> (u64, u64) {
    let mut file = fs::File::open(path).unwrap();
    let mut block = vec![0; 1 << 20];
    let (mut hash, mut size) = (BASIS, 0);
    loop {
        let n = file.read(&mut block).unwrap();
        if n == 0 {
            return (hash, size);
        }
        hash = fnv(hash, &block[..n]);
        size += n as u64;
    }
}

/// Deliberate faults. Each really changes what one frame draws, after the
/// recorder has noted what it meant to draw. A declared fault never passes.
const FAULTS: [&str; 8] = ["nudge", "stale", "clock", "weather", "sun", "rays", "roll", "carry"];

type File = BufWriter<fs::File>;
pub(super) struct Recorder {
    meta: File,
    csv: File,
    raw: File,
    tiles: File,
    uploads: File,
    material: u64,
    fault: String,
    at: usize,
    held: Option<Sample>,
    rows: u32,
    resident: Vec<[u64; 4]>,
    scene: Option<u64>,
    previous: Option<Sample>,
}
impl Recorder {
    /// None unless S259_AUDIT=1. `facts` is the recorder's own configuration.
    pub(super) fn open(out: &Path, facts: &[(&str, String)]) -> Option<Self> {
        if !enabled() {
            return None;
        }
        let fault = env::var("S259_AUDIT_FAULT").unwrap_or_default();
        assert!(
            fault.is_empty() || FAULTS.contains(&fault.as_str()),
            "S259_AUDIT_FAULT must be one of {FAULTS:?}"
        );
        let at = env::var("S259_AUDIT_AT").map_or(0, |v| v.parse().unwrap());
        // An audit never overwrites an earlier one.
        let create = |name: &str| BufWriter::new(fs::File::create_new(out.join(name)).unwrap());
        let mut meta = create("audit.txt");
        writeln!(meta, "version=2").unwrap();
        for (key, value) in facts {
            writeln!(meta, "{key}={value}").unwrap();
        }
        let (hash, size) = file_hash(&env::current_exe().unwrap());
        writeln!(meta, "exe={hash:016x}\nexe_bytes={size}").unwrap();
        if let Some(path) = env::var_os("S259_PATH") {
            let (hash, _) = file_hash(Path::new(&path));
            writeln!(meta, "path={hash:016x}").unwrap();
        }
        let mut vars: Vec<_> = env::vars_os()
            .map(|(k, v)| (k.to_string_lossy().into_owned(), v.to_string_lossy().replace('\n', " ")))
            .filter(|(k, _)| k.starts_with("S259_") || k.starts_with("SKY"))
            .collect();
        vars.sort();
        for (key, value) in vars {
            writeln!(meta, "env.{key}={value}").unwrap();
        }
        writeln!(meta, "fault={fault}\nfault_at={at}").unwrap();
        meta.flush().unwrap();
        let mut csv = create("audit.csv");
        writeln!(csv, "{COLUMNS}").unwrap();
        let mut raw = create("audit.bin");
        raw.write_all(b"S259AUD1").unwrap();
        raw.write_all(&(4 * WORDS as u32).to_le_bytes()).unwrap();
        raw.write_all(&0u32.to_le_bytes()).unwrap();
        let mut tiles = create("audit-tiles.csv");
        writeln!(tiles, "row,scene,tiles").unwrap();
        let mut uploads = create("audit-uploads.csv");
        writeln!(uploads, "period,source_id,index,label,bytes,hash").unwrap();
        SHOT.set(Some(Shot::default()));
        Some(Self {
            meta,
            csv,
            raw,
            tiles,
            uploads,
            material: 0,
            fault,
            at,
            held: None,
            rows: 0,
            resident: Vec::with_capacity(stream::SLOTS),
            scene: None,
            previous: None,
        })
    }

    /// Build a renderer and fingerprint every buffer and texture it uploads.
    /// Every view builds its own, so the record is by period and viewpoint.
    pub(super) fn build(
        &mut self,
        period: usize,
        id: usize,
        make: impl FnOnce() -> FlightRenderer,
    ) -> FlightRenderer {
        let view = format!("{period}.{id}");
        LOADS.set(Some(Vec::new()));
        let renderer = make();
        let (text, loads) = split(LOADS.take().unwrap());
        assert!(!loads.is_empty(), "the upload hooks are not connected");
        assert!(text.iter().any(|t| t.0 == "shader"), "the shader hook is not connected");
        let mut total = 0;
        self.material = material(&loads);
        for (i, load) in loads.iter().enumerate() {
            let Load { label, bytes, hash } = load;
            writeln!(self.uploads, "{period},{id},{i},{label},{bytes},{hash:016x}").unwrap();
            total += bytes;
        }
        writeln!(self.meta, "material.{view}={:016x}\nuploads.{view}={}:{total}", self.material, loads.len()).unwrap();
        // Empty for the night renderer, which has no city page module.
        for (key, hash) in text {
            writeln!(self.meta, "{key}.{view}={hash:016x}").unwrap();
        }
        self.meta.flush().unwrap();
        self.scene = None;
        self.previous = self.held.take();
        renderer
    }

    /// Call right before the timed draw. Returns what that draw must use.
    pub(super) fn before(
        &mut self,
        i: usize,
        s: &mut Session,
        mut sample: Sample,
        mut settings: Settings,
    ) -> (Sample, Settings) {
        SHOT.with_borrow_mut(|shot| {
            let shot = shot.as_mut().unwrap();
            shot.draws = 0;
            shot.frame = None;
        });
        let intended = sample;
        if !self.fault.is_empty() && i == self.at {
            eprintln!("AUDIT FAULT {} in frame {i}", self.fault);
            match self.fault.as_str() {
                // About one millimetre, but never less than one f32 step.
                "nudge" => {
                    let moved = sample.p.x + 0.001;
                    sample.p.x = if moved == sample.p.x { sample.p.x + 0.01 } else { moved };
                }
                "stale" => {
                    sample = self.held.expect("stale needs an earlier frame");
                    assert!(sample.p != intended.p, "stale needs a moving route");
                }
                "clock" => sample.time += 1. / 120.,
                "weather" => s.set_weather(1),
                "sun" => {
                    // Partners share a bake, or omit the same twilight map.
                    settings.time_of_day = match settings.time_of_day {
                        TimeOfDay::Day => TimeOfDay::Dusk,
                        TimeOfDay::Dusk => TimeOfDay::Day,
                        TimeOfDay::Sunset => TimeOfDay::Night,
                        TimeOfDay::Night => TimeOfDay::Sunset,
                    };
                }
                "rays" => s.rays = false,
                // Half a turn about the nose: the mistake in path.txt row 7.
                "roll" => {
                    sample.q = (sample.q * glam::Quat::from_rotation_z(std::f32::consts::PI)).normalize();
                }
                // The aircraft of the viewpoint drawn before this one, if any.
                "carry" => sample = self.previous.unwrap_or(sample),
                _ => unreachable!(),
            }
        }
        self.held = Some(intended);
        (sample, settings)
    }

    /// Call once after every draw, outside the serial loop's timing. `key` holds
    /// the first five columns. With frames in flight the hashing falls between
    /// two frames and counts as CPU time there, about as long in both arms.
    pub(super) fn row(&mut self, i: usize, key: &str, r: &Renderer, s: &mut Session) {
        match self.fault.as_str() {
            "weather" => s.set_weather(0),
            "rays" => s.rays = true,
            _ => {}
        }
        // Residency changes only in `advance`. `draw_scene` calls it before it
        // encodes anything, so the set is still the one this frame drew.
        self.resident.clear();
        for (&id, g) in &r.terrain.borrow().active {
            self.resident
                .push([id as u64, g.v.size(), g.i.size(), g.cut.into()]);
        }
        self.resident.sort_unstable();
        let scene = fnv(BASIS, bytemuck::cast_slice(&self.resident));
        if self.scene.replace(scene) != Some(scene) {
            write!(self.tiles, "{},{scene:016x},", self.rows).unwrap();
            for [id, ..] in &self.resident {
                write!(self.tiles, "{id} ").unwrap();
            }
            writeln!(self.tiles).unwrap();
        }
        SHOT.with_borrow(|shot| {
            let shot = shot.as_ref().unwrap();
            let u = shot.frame.expect("draw_scene did not reach the audit hook");
            let bytes = bytemuck::bytes_of(&u);
            self.raw.write_all(&self.rows.to_le_bytes()).unwrap();
            self.raw.write_all(&(i as u32).to_le_bytes()).unwrap();
            self.raw.write_all(bytes).unwrap();
            let of = |k: usize| digest(bytes, GROUPS[k].1, BASIS);
            let fx = [
                &shot.crests.to_le_bytes()[..],
                &(shot.instances.len() as u64).to_le_bytes()[..],
                &shot.instances[..],
                &shot.trails[..],
            ]
            .iter()
            .fold(BASIS, |h, part| fnv(h, part));
            let material = digest(bytes, GROUPS[6].1, fnv(BASIS, &self.material.to_le_bytes()));
            writeln!(
                self.csv,
                "{key},{},{},{},{},{:016x},{:016x},{:016x},{:016x},{:016x},{:016x},{fx:016x},{scene:016x},{material:016x}",
                shot.draws, shot.period, shot.model, shot.fx, of(0), of(1), of(2), of(3), of(4), of(5),
            )
            .unwrap();
        });
        self.rows += 1;
    }

    /// A run without this mark was cut short and is not evidence.
    pub(super) fn finish(mut self) {
        for file in [&mut self.csv, &mut self.raw, &mut self.tiles, &mut self.uploads] {
            file.flush().unwrap();
        }
        writeln!(self.meta, "rows={}\ncomplete=1", self.rows).unwrap();
        self.meta.flush().unwrap();
        SHOT.set(None);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fnv_matches_published_vectors() {
        assert_eq!(fnv(BASIS, b""), 0xcbf2_9ce4_8422_2325);
        assert_eq!(fnv(BASIS, b"a"), 0xaf63_dc4c_8601_ec8c);
        assert_eq!(fnv(BASIS, b"foobar"), 0x8594_4171_f739_67e8);
        assert_eq!(fnv(fnv(BASIS, b"foo"), b"bar"), fnv(BASIS, b"foobar"));
    }

    #[test]
    fn word_table_follows_the_uniform_layout() {
        macro_rules! at {
            ($($field:ident $word:literal),*) => {
                $(assert_eq!(std::mem::offset_of!(Uniforms, $field), 4 * $word, stringify!($field));)*
            };
        }
        at!(vp 0, inv 16, body 32, light 48, district 64, eye 80, origin 84, sun 88,
            controls 92, tail 96, flap 100, power 104, gear 108, size 112, direction 116,
            pavement 120, flight 132, panel 136, engine 140, seat 144, page 148, system 152,
            tanks 156, pulse 160, aero 164, climate 168, optics 172, atmosphere 176,
            canopy_origin 180, parallel_field 184);
    }

    /// Fault injection for every word: one changed bit moves one group.
    #[test]
    fn every_word_moves_exactly_one_group() {
        let mut bytes = [0u8; 4 * WORDS];
        let all = |b: &[u8]| GROUPS.map(|(_, spans)| digest(b, spans, BASIS));
        let clean = all(&bytes);
        for word in 0..WORDS {
            bytes[4 * word] ^= 1;
            let moved = all(&bytes).iter().zip(&clean).filter(|(a, b)| a != b).count();
            assert_eq!(moved, 1, "word {word}");
            bytes[4 * word] ^= 1;
        }
    }

    #[test]
    fn shader_text_is_kept_apart_from_materials() {
        LOADS.set(Some(Vec::new()));
        upload("a,b", b"a");
        shader("shader", "foobar");
        let (text, loads) = split(LOADS.take().unwrap());
        assert_eq!(text, [("shader".to_owned(), 0x8594_4171_f739_67e8)]);
        assert_eq!((loads.len(), loads[0].label.as_str()), (1, "a b"));
        let by_hand = fnv(fnv(fnv(BASIS, b"a b"), &1u64.to_le_bytes()), &loads[0].hash.to_le_bytes());
        assert_eq!(material(&loads), by_hand);
    }

    #[test]
    fn hooks_are_silent_until_armed() {
        let mut u = Uniforms::zeroed();
        u.eye[3] = 7.;
        let jet = Model::Jet { arc49: false };
        let settings = Settings::default();
        frame(&u, &[], &settings, jet);
        instances(&[[1.; 12]], 1);
        upload("ignored", &[1]);
        assert!(SHOT.with_borrow(|s| s.is_none()) && LOADS.with_borrow(|l| l.is_none()));

        SHOT.set(Some(Shot::default()));
        LOADS.set(Some(Vec::new()));
        frame(&u, &[[2.; 12]], &settings, jet);
        instances(&[[1.; 12]; 3], 2);
        upload("kept", b"a");
        let shot = SHOT.take().unwrap();
        let loads = LOADS.take().unwrap();
        assert_eq!((shot.draws, shot.period, shot.model, shot.fx), (1, 1, 7, 1));
        assert_eq!((shot.crests, shot.instances.len(), shot.trails.len()), (2, 144, 48));
        assert_eq!(shot.frame.unwrap().eye[3], 7.);
        assert_eq!((loads.len(), loads[0].bytes, loads[0].hash), (1, 1, 0xaf63_dc4c_8601_ec8c));
    }
}
