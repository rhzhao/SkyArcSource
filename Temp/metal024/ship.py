from pathlib import Path
def edit(path,*pairs):
 p=Path(path)
 s=p.read_text()
 for a,b in pairs:
  assert s.count(a)==1,(path,a,s.count(a))
  s=s.replace(a,b)
 p.write_text(s)
a='graphics/src/apple/'
edit('graphics/native_shaders.rs',('            fs::write(dir.join("daylight.metal"), period_library(library.clone(), false)).unwrap();','''            let day = period_library(library.clone(), false);
            // Freeze only uniform reads covered by use_daylight + use_clear_dusk.
            // Do not fold cloud movement, eclipse, sun direction or visibility of surfaces.
            let mut clear = day.clone();
            for (field, value, count) in [
                ("g.sun.w", "0.24f", 35),
                ("g.climate.x", "0.0f", 40),
                ("g.atmosphere.x", "0.0f", 7),
            ] {
                assert_eq!(clear.matches(field).count(), count, "review clear dusk: {field}");
                clear = clear.replace(field, value);
            }
            fs::write(dir.join("clear_dusk.metal"), clear).unwrap();
            fs::write(dir.join("daylight.metal"), day).unwrap();'''))
edit(a+'pipeline.rs',('    pub(super) fn daylight(d:', '''    pub(super) fn clear_dusk(d: &DeviceRef) -> Result<Self, String> {
        Self::compile(d, true, include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal")))
    }

    pub(super) fn daylight(d:'''),
('            Programs::daylight(&d).unwrap();','            Programs::daylight(&d).unwrap();\n            Programs::clear_dusk(&d).unwrap();'),
('    assert_ne!(hardware, daylight);','''    assert_ne!(hardware, daylight);
    let clear = include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal"));
    assert_eq!(clear, daylight.replace("g.sun.w", "0.24f")
        .replace("g.climate.x", "0.0f").replace("g.atmosphere.x", "0.0f"));'''),
('[hardware, daylight, nocturnal, night]', '[hardware, daylight, clear, nocturnal, night]'),
('source == daylight);','source == daylight || source == clear);'),
('[hardware, daylight, nocturnal, night, raster]', '[hardware, daylight, clear, nocturnal, night, raster]'))
edit(a+'geometry.rs',('    pub fn shadow_grove(','''    pub(super) fn has_trees(&self) -> bool {
        self.tail != 0
    }
    pub fn shadow_grove('''))
edit(a+'frame.rs',('leaf_center(sun, s.p + eye)','leaf_center(sun, s.p + eye, 12.)'),
('fn leaf_center(sun: Vec3, eye: Vec3)', 'pub(super) fn leaf_center(sun: Vec3, eye: Vec3, step: f32)'),
('a.dot(eye) / 12.).round_ties_even() * 12.', 'a.dot(eye) / step).round_ties_even() * step'),
('impl Uniforms {','''#[test]
fn clear_dusk_keeps_the_entire_canopy_filter_in_bounds() {
    let sun = TimeOfDay::Dusk.sun();
    let right = sun.cross(Vec3::Y).normalize();
    let axes = [right, right.cross(sun), sun];
    for i in -400..=400 {
        let eye = Vec3::new(60., 8., -59.7) * i as f32;
        let center = leaf_center(sun, eye, 120.);
        for (axis, snapped) in axes.into_iter().zip(center) {
            assert_eq!(snapped % 12., 0.);
            let error = (axis.dot(eye) - snapped).abs();
            assert!(error <= 60.01 && error + 620. + 2. < 768.);
        }
    }
}

impl Uniforms {'''))
edit(a+'scene.rs',('#[test]\nfn daylight_matches', '''fn use_clear_dusk(daylight: bool, time: TimeOfDay, u: &Uniforms) -> bool {
    daylight && time == TimeOfDay::Dusk && u.climate[0] == 0. && u.atmosphere[0] == 0.
}

#[test]
fn daylight_matches'''),
('        assert_eq!(check(&v, &u), t.direct_sun());','''        assert_eq!(check(&v, &u), t.direct_sun());
        assert_eq!(use_clear_dusk(check(&v, &u), t, &u), t == TimeOfDay::Dusk);
        assert!(!use_clear_dusk(false, t, &u));
        for (weather, range) in [(1., 0.), (2., 0.), (0., 16000.), (0., f32::NAN)] {
            let mut wet = u;
            wet.climate[0] = weather;
            wet.atmosphere[0] = range;
            assert!(!use_clear_dusk(check(&v, &wet), t, &wet));
        }
        assert!(!check(&v, &u.mirror()));'''),
('    specialized: bool,','    specialized: bool,\n    clear: bool,'),
('    daylight: Option<Programs>,','    daylight: Option<Programs>,\n    clear_dusk: Option<Programs>,'),
('        self.daylight = None;', '        self.daylight = None;\n        self.clear_dusk = None;'),
('        let sampler = SamplerDescriptor::new();','''        let clear_dusk = daylight.as_ref().and_then(|_| {
            let start = Instant::now();
            let before = d.current_allocated_size();
            match objc::rc::autoreleasepool(|| Programs::clear_dusk(d)) {
                Ok(programs) => {
                    eprintln!("SkyArc clear dusk ready in {:?} (+{} bytes)", start.elapsed(),
                        d.current_allocated_size().saturating_sub(before));
                    Some(programs)
                }
                Err(e) => {
                    eprintln!("SkyArc clear dusk using daylight D: {e}");
                    None
                }
            }
        });
        let sampler = SamplerDescriptor::new();'''),
('            daylight,','            daylight,\n            clear_dusk,'),
('        // Select once for every encoder.', '''        let clear = self.clear_dusk.is_some() && use_clear_dusk(specialized, time, &u);
        let pipes = self.clear_dusk.as_ref().filter(|_| clear).unwrap_or(pipes);
        if clear {
            // Still 1 m per texel. Even on the snap boundary all receivers
            // plus a filter margin fit in the light plane (60+620+2 < 768).
            u.leaf_center = frame::leaf_center(time.sun(), absolute, 120.);
        }
        // Select once for every encoder.'''),
('                specialized,','                specialized,\n                clear,'),
('                    && self.stream.active.contains_key(&tile.id)','''                    && self.stream.active.get(&tile.id).is_some_and(|g| !clear || g.has_trees())'''))
edit(a+'review.rs',('        scene.use_reference();','''        if env::var_os("SKYARC_SHIP_MOTION").is_some() {
            assert!(!daylight && !paired && variants == "A" && mode == "motion");
        } else {
            scene.use_reference();
        }'''))
edit('platform/Apple/build-native.sh',('CFBundleVersion="202"', 'CFBundleVersion="203"'))
