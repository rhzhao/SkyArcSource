from pathlib import Path
def sub(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
a=Path('graphics/src/apple')
p=Path('graphics/native_shaders.rs')
s=p.read_text()
sub('// Apply the approved D substitution to the final MSL, as in Build 189.', '''// Build 189 D and Build 191 N both specialize the two predicates in MSL.
// The sun direction, sky, lamps, RT and material inputs remain frame data.''')
sub('fn daylight_library(mut msl: String)', 'fn period_library(mut msl: String, night: bool)')
sub('        msl.replace_range(start..end, "    return false;");','''        let on = night && name == "at_night";
        msl.replace_range(start..end, if on { "    return true;" } else { "    return false;" });''')
sub('fs::write(dir.join("daylight.metal"), daylight_library(library)).unwrap();','''fs::write(dir.join("daylight.metal"), period_library(library.clone(), false)).unwrap();
            fs::write(dir.join("nocturnal.metal"), period_library(library, true)).unwrap();''')
p.write_text(s)
p=a/'pipeline.rs';s=p.read_text()
sub('    // Only the mixed town draw in the main pass passed the mobile image\n    // and presentation checks. Do not specialize the facade or mirror here.', '''    #[cfg(any(target_os = "ios", test))]
    pub(super) fn nocturnal(d: &DeviceRef) -> Result<Self, String> {
        Self::compile(d, true, include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal")))
    }

    // Fall back to the former mixed town PSO if the full night library fails.''')
sub('            Programs::night_town(&d).unwrap();','''            Programs::night_town(&d).unwrap();
            Programs::nocturnal(&d).unwrap();''')
sub('    assert_ne!(hardware, daylight);','''    let nocturnal = include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal"));
    assert_ne!(hardware, nocturnal);
    assert_ne!(daylight, nocturnal);
    assert_ne!(hardware, daylight);''')
sub('        let function = daylight.split_once', '''        let n = nocturnal.split_once(&format!("\\nbool {name}(\\n")).unwrap().1;
        let code = n.split_once(") {\\n").unwrap().1.split_once("\\n}").unwrap().0.trim();
        assert_eq!(code, if name == "at_night" { "return true;" } else { "return false;" });
        let function = daylight.split_once''')
s=s.replace('[hardware, daylight, night', '[hardware, daylight, nocturnal, night')
p.write_text(s)
p=a/'scene.rs';s=p.read_text()
assert s.count('#[cfg(target_os = "ios")]')==4
s=s.replace('#[cfg(target_os = "ios")]', '#[cfg(any(target_os = "ios", test))]')
sub('        && frame.sun[3] == 0.', '''        && frame.sun[3] == 0.
        && Vec3::from_slice(&frame.sun) == time.sun()''')
sub('    let night = TimeOfDay::Night;', '''    let night = TimeOfDay::Night;
    frame.sun = night.sun().extend(0.).to_array();''')
sub('    frame.sun[3] = f32::EPSILON;', '''    frame.canopy_origin[3] = 23.;
    assert!(!use_night_town(night, 1, true, true, &frame));
    frame.canopy_origin[3] = 0.;
    frame.sun[0] = -frame.sun[0];
    assert!(!use_night_town(night, 1, true, true, &frame));
    frame.sun = night.sun().extend(0.).to_array();
    frame.sun[3] = f32::EPSILON;''')
sub('    night_town: Option<RenderPipelineState>,','''    nocturnal: Option<Programs>,
    #[cfg(any(target_os = "ios", test))]
    night_town: Option<RenderPipelineState>,''')
sub('        self.daylight = None;', '''        self.daylight = None;
        self.nocturnal = None;
        self.night_town = None;''')
start=s.index('        let night_town = rt.as_ref().and_then')
end=s.index('        let daylight = rt.',start)
s=s[:start]+'''        let (nocturnal, night_town) = if rt.is_some() && super::mobile_profile() {
            let start = Instant::now();
            let before = d.current_allocated_size();
            objc::rc::autoreleasepool(|| match Programs::nocturnal(d) {
                Ok(n) => {
                    eprintln!("SkyArc night N ready in {:?} (+{} bytes)", start.elapsed(),
                        d.current_allocated_size().saturating_sub(before));
                    (Some(n), None)
                }
                Err(e) => {
                    eprintln!("SkyArc night N unavailable, using existing town path: {e}");
                    let old = Programs::night_town(d).map_err(|error| {
                        eprintln!("SkyArc night town using regular hardware RT: {error}");
                    }).ok();
                    (None, old)
                }
            })
        } else {
            (None, None)
        };
'''+s[end:]
sub('            night_town,','''            nocturnal,
            #[cfg(any(target_os = "ios", test))]
            night_town,''')
sub('        let clip = planes(v.vp);','''        // Select once for every encoder. A night frame never creates a
        // foliage or district sunlight cache, so the daylight key stays valid.
        #[cfg(any(target_os = "ios", test))]
        let eligible_night = use_night_town(time, v.quality, !map && !v.map, hardware.is_some(), &u);
        #[cfg(any(target_os = "ios", test))]
        let pipes = self.nocturnal.as_ref().filter(|_| eligible_night).unwrap_or(pipes);
        let clip = planes(v.vp);''')
sub('let town = if use_night_town(time, v.quality, !map && !v.map, hardware.is_some(), &u) {','let town = if eligible_night {')
p.write_text(s)
