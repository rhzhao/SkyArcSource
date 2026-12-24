//! Flight only. Specialize the city's four planar reflection fragments.
//! Geometry, vertex programs, and the main view use the original RT library.
//! The cache belongs to this Scene/device. A late worker cannot publish into
//! a replacement Scene, and no render command or drawable is held by it.
use super::{frame::Uniforms, pipeline::specialized};
use crate::period::TimeOfDay;
use metal::*;
use std::sync::mpsc;

const TIMES: [TimeOfDay; 4] = [
    TimeOfDay::Day,
    TimeOfDay::Dusk,
    TimeOfDay::Sunset,
    TimeOfDay::Night,
];
const SOURCE: &str = include_str!(concat!(env!("OUT_DIR"), "/city.metal"));

#[derive(PartialEq, Debug, Clone, Copy)]
struct Key {
    time: TimeOfDay,
    gain: f32,
    bits: f32,
}

impl Key {
    fn new(time: TimeOfDay) -> Self {
        let look = time.look();
        Self {
            time,
            gain: look.intensity,
            bits: look.bits() as f32,
        }
    }

    fn matches(self, u: &Uniforms) -> bool {
        // Compare the exact inputs that were folded. Changing the sun
        // direction, camera, level of detail or wind needs no new library.
        u.sun[3] == self.gain
            && u.canopy_origin[3] == self.bits
            && u.origin[3] == 1.
            && u.optics[..2] == [1., 1.]
    }
}

pub(super) struct City {
    key: Key,
    pub facade: RenderPipelineState,
    pub town: RenderPipelineState,
    pub clipped_facade: RenderPipelineState,
    pub clipped_town: RenderPipelineState,
}

impl City {
    fn build(
        d: &DeviceRef,
        base: &LibraryRef,
        fragment: &LibraryRef,
        key: Key,
    ) -> Result<Self, String> {
        let pipe = |vs, fs| {
            let values = FunctionConstantValues::new();
            for (i, value) in [key.gain, key.bits, 1.0].iter().enumerate() {
                values.set_constant_value_at_index(
                    (value as *const f32).cast(),
                    MTLDataType::Float,
                    i as _,
                );
            }
            specialized(d, base, fragment, vs, fs, values)
        };
        Ok(Self {
            key,
            facade: pipe("facade_vs", "facade_fs")?,
            town: pipe("settlement_vs", "land_fs")?,
            clipped_facade: pipe("facade_vs", "facade_clip_fs")?,
            clipped_town: pipe("settlement_vs", "mirror_land_fs")?,
        })
    }
}

#[derive(Default)]
pub(super) struct Cache {
    ready: [Option<City>; 4],
    pending: Option<mpsc::Receiver<City>>,
}

fn prepare(d: &DeviceRef, tx: mpsc::Sender<City>) -> Result<(), String> {
    let options = CompileOptions::new();
    let base = d.new_library_with_source(
        include_str!(concat!(env!("OUT_DIR"), "/hardware.metal")),
        &options,
    )?;
    let fragment = d.new_library_with_source(SOURCE, &options)?;
    for time in TIMES {
        // Publish a complete set together. A missing variant always falls
        // through to the same general hardware-RT pipeline used before.
        let result = objc::rc::autoreleasepool(|| City::build(d, &base, &fragment, Key::new(time)));
        match result {
            Ok(pipes) => {
                if tx.send(pipes).is_err() {
                    break;
                }
            }
            Err(err) => eprintln!("A1 reflection {time:?} using general RT: {err}"),
        }
    }
    Ok(())
}

impl Cache {
    pub fn start(d: &DeviceRef, rt: bool) -> Self {
        if !rt || !super::mobile_profile() {
            return Self::default();
        }
        let (tx, rx) = mpsc::channel();
        let device = d.to_owned();
        let job = move || {
            objc::rc::autoreleasepool(|| {
                if let Err(err) = prepare(&device, tx) {
                    eprintln!("A1 reflections using general RT: {err}");
                }
            })
        };
        // Reference captures must not depend on worker scheduling. The
        // ordinary Mac and the frozen shader-cycle controls stay unchanged.
        #[cfg(test)]
        {
            if std::env::var_os("SKYARC_TEST_REFLECTIONS").is_none() {
                return Self::default();
            }
            job();
        }
        #[cfg(not(test))]
        if let Err(err) = std::thread::Builder::new()
            .name("skyarc-reflections".into())
            .spawn(job)
        {
            eprintln!("A1 reflections using general RT: {err}");
            return Self::default();
        }
        Self {
            ready: Default::default(),
            pending: Some(rx),
        }
    }

    pub fn select(&mut self, time: TimeOfDay, u: &Uniforms, eligible: bool) -> Option<&City> {
        if !eligible {
            return None;
        }
        while let Some(rx) = &self.pending {
            match rx.try_recv() {
                Ok(city) => {
                    let i = city.key.time as usize;
                    eprintln!("A1 reflection ready {:?}", city.key.time);
                    self.ready[i] = Some(city);
                }
                Err(mpsc::TryRecvError::Empty) => break,
                Err(mpsc::TryRecvError::Disconnected) => self.pending = None,
            }
        }
        self.ready[time as usize]
            .as_ref()
            .filter(|p| p.key.matches(u))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use bytemuck::Zeroable;

    #[test]
    fn accepts_only_matching_reflection_inputs() {
        for (index, time) in TIMES.into_iter().enumerate() {
            let key = Key::new(time);
            assert_eq!(index, time as usize);
            let mut u = Uniforms::zeroed();
            u.sun[3] = key.gain;
            u.canopy_origin[3] = key.bits;
            u.optics = [1., 1., 0.4, 1.8];
            u.origin[3] = 1.;
            assert!(key.matches(&u));
            for other in TIMES {
                assert_eq!(Key::new(other).matches(&u), time == other)
            }
            for field in 0..5 {
                let mut changed = u;
                match field {
                    0 => changed.sun[3] += 0.01,
                    1 => changed.canopy_origin[3] += 1.,
                    2 => changed.optics[0] = 0.,
                    3 => changed.optics[1] = 0.,
                    _ => changed.origin[3] = 0.,
                }
                assert!(!key.matches(&changed));
            }
        }
    }
    #[test]
    fn retains_hardware_intersections_and_dynamic_components() {
        assert_eq!(SOURCE.matches("tracer.intersect(").count(), 5);
        assert_eq!(SOURCE.matches("accept_any_intersection(true)").count(), 2);
        assert_eq!(SOURCE.matches("[[function_constant(").count(), 3);
        for expr in [
            "sun.w",
            "canopy_origin.w",
            "optics.x",
            "optics.y",
            "origin.w",
        ] {
            assert!(!SOURCE.contains(&format!(" = g.{expr};")));
        }
        assert!(SOURCE.contains(" = g.sun;") && SOURCE.contains(" = g.origin;"));
        assert!(!SOURCE.contains("flight_hit(") && !SOURCE.contains("relief_hit("));
    }
}
