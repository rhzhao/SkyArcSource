from pathlib import Path
A=Path('graphics/src/apple')
p=Path('graphics/shaders/common.wgsl')
s=p.read_text().replace('g.sun.w>0.&&g.sun.w<.5','(g.sun.w>0.&&g.sun.w<.5)||afterglow()')
s=s.replace('fn wind_coord(p:vec3f)->vec3f{','''fn wind_coord(p:vec3f)->vec3f{
 // Weather can still add an overcast bank. Anchor it to the same map as
 // the two twilight layers, including erosion used by the cockpit.
 if afterglow(){return p*vec3f(.00037,.00064,.00037)+vec3f(0.,42.,3.81);}''').replace('let q=wind_coord(pos);','if afterglow() && g.climate.x==0. {return 0.;}\n let q=wind_coord(pos);').replace('vec3f(0.,-g.eye.w*.009,0.)','vec3f(0.,select(-g.eye.w*.009,0.,afterglow()),0.)')
s=s.replace('if span.y<=span.x{return vec4f(0.,0.,0.,1.);}','if span.y<=span.x || (afterglow() && g.climate.x==0.) {return vec4f(0.,0.,0.,1.);}')
s=s.replace('fn twilight_veil(c:vec3f,ray:vec3f,d:f32)->vec3f{','fn twilight_veil(c:vec3f,ray:vec3f,d:f32)->vec3f{')
p.write_text(s)
p=Path('graphics/native_shaders.rs');s=p.read_text()
s=s.replace('pub(super) fn generate() {','''// Apply the approved D substitution to the final MSL, as in Build 189.
// Keep every entry point, argument, hardware intersection and sampling site.
// An emitter change that affects the function boundary must fail the build.
fn daylight_library(mut msl: String) -> String {
    for name in ["at_night", "period_has"] {
        let marker = format!("\\nbool {name}(\\n");
        assert_eq!(msl.matches(&marker).count(), 1, "expected unique {name}");
        let i = msl.find(&marker).unwrap();
        let start = i + msl[i..].find(") {\\n").unwrap() + 4;
        let end = start + msl[start..].find("\\n}\\n").unwrap();
        let body = &msl[start..end];
        assert!(body.contains("return ") && !body.contains('{') && !body.contains('}'));
        assert!(body.contains(if name == "at_night" { "g.sun.w" } else { "g.canopy_origin.w" }));
        msl.replace_range(start..end, "    return false;");
    }
    msl
}

pub(super) fn generate() {''')
s=s.replace('fs::write(dir.join(format!("{name}.metal")), compile(&source, rt)).unwrap();\n        if rt {','''let library = compile(&source, rt);
        fs::write(dir.join(format!("{name}.metal")), &library).unwrap();
        if rt {
            fs::write(dir.join("daylight.metal"), daylight_library(library)).unwrap();''')
p.write_text(s)
p=A/'pipeline.rs';s=p.read_text()
s=s.replace('    // Only the mixed town draw','''    pub(super) fn daylight(d: &DeviceRef) -> Result<Self, String> {
        Self::compile(d, true, include_str!(concat!(env!("OUT_DIR"), "/daylight.metal")))
    }

    // Only the mixed town draw''').replace('Programs::night_town(&d).unwrap();','Programs::night_town(&d).unwrap();\n            Programs::daylight(&d).unwrap();')
s=s.replace('assert_ne!(hardware, night);','''let daylight = include_str!(concat!(env!("OUT_DIR"), "/daylight.metal"));
    assert_ne!(hardware, daylight);
    assert_ne!(hardware, night);
    for name in ["at_night", "period_has"] {
        let function = daylight.split_once(&format!("\\nbool {name}(\\n")).unwrap().1;
        assert_eq!(function.split_once(") {\\n").unwrap().1.split_once("\\n}").unwrap().0.trim(), "return false;");
    }''').replace('in [hardware, night]', 'in [hardware, daylight, night]').replace('in [hardware, night, raster]', 'in [hardware, daylight, night, raster]')
p.write_text(s)
p=A/'scene.rs';s=p.read_text()
s=s.replace('        && frame.sun[3] == 0.', '        && frame.sun[3] == 0.\n        && frame.canopy_origin[3] == 0.')
s=s.replace('// The caller has already excluded preview,', '''// Build 189 D, ported as a complete hardware library. Select once, before
// projection and reflection, so the entire command buffer uses one snapshot.
// A changed light, new feature bit or continuous clock keeps the generic path.
fn use_daylight(time: TimeOfDay, v: &View, flight: bool, hw: bool, u: &Uniforms) -> bool {
    let gain = match time {
        TimeOfDay::Day => 1.,
        TimeOfDay::Dusk => 0.24,
        _ => return false,
    };
    flight && !v.map && !v.preview && v.rays && v.quality == 1 && hw
        && u.origin[3] == 0. && u.sun[3] == gain && u.sun[1] > 0.
        && u.optics[0] == 1. && u.canopy_origin[3] == 0.
        && Vec3::from_slice(&u.sun) == time.sun()
}

#[test]
fn daylight_matches_only_validated_periods_and_frames() {
    use bytemuck::Zeroable;
    let mut u = Uniforms::zeroed();
    let mut v = View { pose: crate::session::Sample::map(Vec3::ZERO, 1.),
        eye: Vec3::ZERO, vp: Mat4::IDENTITY, quality: 1, period: 0,
        preview: false, rays: true, map: false, camera: 0 };
    u.optics[0] = 1.;
    for t in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        u.sun = t.sun().extend(t.look().intensity).to_array();
        u.canopy_origin[3] = t.look().bits() as f32;
        let check = |v: &View, u: &Uniforms| use_daylight(t, v, true, true, u);
        assert_eq!(check(&v, &u), t.direct_sun());
        assert!(!use_daylight(t, &v, false, true, &u));
        assert!(!use_daylight(t, &v, true, false, &u));
        v.preview = true;
        assert!(!check(&v, &u));
        v.preview = false;
        v.map = true;
        assert!(!check(&v, &u));
        v.map = false;
        for q in [0, 2] { v.quality = q; assert!(!check(&v, &u)); }
        v.quality = 1;
        u.canopy_origin[3] = 1.;
        assert!(!check(&v, &u));
        u.canopy_origin[3] = 0.;
        u.sun[3] = f32::EPSILON;
        assert!(!check(&v, &u));
    }
}

// The caller has already excluded preview,''')
s=s.replace('    center: [f32; 4],\n    time:', '    center: [f32; 4],\n    specialized: bool,\n    time:')
s=s.replace('    rt: Option<(Programs, Trace)>,','    rt: Option<(Programs, Trace)>,\n    daylight: Option<Programs>,')
s=s.replace('        let sampler = SamplerDescriptor::new();','''        let daylight = rt.as_ref().and_then(|_| {
            let start = Instant::now();
            let before = d.current_allocated_size();
            let result = objc::rc::autoreleasepool(|| Programs::daylight(d));
            match result {
                Ok(library) => {
                    eprintln!("SkyArc daylight D ready in {:?} (+{} bytes)", start.elapsed(),
                        d.current_allocated_size().saturating_sub(before));
                    Some(library)
                }
                Err(e) => {
                    eprintln!("SkyArc daylight D using regular hardware RT: {e}");
                    None
                }
            }
        });
        let sampler = SamplerDescriptor::new();''')
s=s.replace('            raster,\n            rt,','            raster,\n            rt,\n            daylight,')
s=s.replace('        let clip = planes(v.vp);','''        let specialized = self.daylight.is_some() && use_daylight(time, v, !map, hardware.is_some(), &u);
        let pipes = self.daylight.as_ref().filter(|_| specialized).unwrap_or(pipes);
        let clip = planes(v.vp);''')
s=s.replace('                center: u.leaf_center,','                center: u.leaf_center,\n                specialized,')
s=s.replace('            if !self.full_mirror && !map && absolute.y >= 64. {\n                self.cover.mask(','''            let mut cull = None;
            if !self.full_mirror && !map && absolute.y >= 64. {
                cull = self.cover.mask(''').replace('                    &mut self.rects,\n                );','                    &mut self.rects,\n                ).project(Mat4::from_cols_array(&rev.vp), s.p);')
s=s.replace('|t| visible(&sides, t) && range(t, 0.18),','|t| visible(&sides, t) && range(t, 0.18)\n                        && !(m.facade && cull.as_ref().is_some_and(|c| c.occludes(t))),').replace('                    |t| visible(&sides, t),\n                );\n            }\n            e.set_depth_stencil_state(&self.alpha);','                    |t| visible(&sides, t) && !cull.as_ref().is_some_and(|c| c.occludes(t)),\n                );\n            }\n            e.set_depth_stencil_state(&self.alpha);')
p.write_text(s)
