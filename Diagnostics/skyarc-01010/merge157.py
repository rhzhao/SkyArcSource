from pathlib import Path
g=Path('graphics')
p=g/'src/world/lighting/period.rs'
s=p.read_text().replace('/// in common.wgsl). Shaders still read `sunset()` today; these let the\n/// water and sky code move to per-feature switches without a layout change.', '/// in common.wgsl). Water, wave strength and shore foam are independent.')
s=s.replace('    pub const SUNSET_RIDGES: u32 = 8;', '    pub const SUNSET_RIDGES: u32 = 8;\n    pub const STRONG_WAVES: u32 = 16;')
s=s.replace('    pub lit_water: bool,','    pub lit_water: bool,\n    /// Larger wave displacement and wind chop, independent of water tint.\n    pub strong_waves: bool,').replace('        if self.coast_spray', '        if self.strong_waves { b |= bits::STRONG_WAVES; }\n        if self.coast_spray')
for value in ['true','false']:
 s=s.replace('            lit_water: '+value+',','            lit_water: '+value+',\n            strong_waves: '+value+',')
s=s.replace('bits(), 15','bits(), 31').replace('            assert_eq!(l.bits()', '            assert_eq!(t.sun(), t.bake().direction(t.daylight()));\n            assert_eq!(l.bits()')
# checks belong in the renderer where the methods are private
s=s.replace('            assert_eq!(t.sun(), t.bake().direction(t.daylight()));\n','')
p.write_text(s)
p=g/'src/gpu.rs'
s=p.read_text().replace('        self.bake().direction(self.daylight())','        Vec3::from_array(self.look().sun).normalize()').replace('    fn intensity(self) -> f32 {\n        self.look().intensity\n    }\n','').replace('sunset.next().intensity()', 'sunset.next().look().intensity')
s=s.replace('        assert_eq!(mirror_weight(800.', '        assert_eq!(time.sun(), time.bake().direction(time.daylight()));\n        assert_eq!(mirror_weight(800.')
s=s.replace('        // Shader flag (canopy_origin.z): raster district cache, no aircraft.\n        let map_raster = map && !rays;\n','').replace('map_raster','map')
s=s.replace('''            // The settled map has no aircraft: the cleared depth keeps
            // flight_sun unshadowed while it shares the flight shader path.
            if !is_scene && map {
                continue;
            }
''','')
s=s.replace('                &mut history[count..count + surf::LIMIT],','                sun,\n                &mut history[count..count + surf::LIMIT],')
s=s.replace('        let rays = session.is_none_or(|v| v.rays) && !settings.economy && !preview;', '''        let quality = SceneQuality::resolve(settings.economy, preview, session.is_none_or(|v| v.rays));
        let rays = quality == SceneQuality::Rays;''')
s=s.replace('night || settings.economy || preview','night || quality == SceneQuality::Economy').replace('if settings.economy || preview { 0. } else { mirror_weight(s.p.y + eye.y, settings.time_of_day, rays) }','quality.mirror(settings.time_of_day, s.p.y + eye.y)').replace('if settings.economy || preview { -1. } else { u8::from(rays) as f32 }','quality as i8 as f32')
i=s.index('// Planar sea reflection')
s=s[:i]+'''/// Same material and shadow paths in flight and in the settled map.
/// Upscaling is a separate display choice handled by the Apple hosts.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[repr(i8)]
enum SceneQuality {
    Economy = -1,
    Raster = 0,
    Rays = 1,
}
impl SceneQuality {
    fn resolve(economy: bool, preview: bool, rays_requested: bool) -> Self {
        if economy || preview { Self::Economy }
        else if rays_requested { Self::Rays }
        else { Self::Raster }
    }

    fn mirror(self, time: TimeOfDay, elevation: f32) -> f32 {
        match self {
            Self::Economy => 0.,
            _ => mirror_weight(elevation, time, self == Self::Rays),
        }
    }
}

#[test]
fn scene_quality_overrides_rays_only_for_economy_and_preview() {
    use SceneQuality::*;
    for manual in [false, true] {
        assert_eq!(SceneQuality::resolve(true, false, manual), Economy);
        assert_eq!(SceneQuality::resolve(false, true, manual), Economy);
        assert_eq!(SceneQuality::resolve(true, true, manual), Economy);
    }
    assert_eq!(SceneQuality::resolve(false, false, true), Rays);
    assert_eq!(SceneQuality::resolve(false, false, false), Raster);
    for time in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        assert_eq!(Economy.mirror(time, 10.), 0.);
        assert!(Rays.mirror(time, 565.) > 0.99);
    }
}

'''+s[i:]
p.write_text(s)
p=g/'src/gpu/surf.rs'
s=p.read_text().replace('cell: Option<Vec3>', 'cell: Option<(Vec3, Vec3)>').replace('origin: Vec3, out:', 'origin: Vec3, sun: Vec3, out:').replace('Some(cell)','Some((cell, sun))').replace('Vec3::splat(8.), &mut self.anchors','Vec3::splat(8.), sun, &mut self.anchors').replace('locate(eye: Vec3, anchors:', 'locate(eye: Vec3, sun: Vec3, anchors:').replace('eclipse(center, super::TimeOfDay::Sunset.sun())', 'eclipse(center, sun)').replace('    let mut coast = Coast::default();','    let mut coast = Coast::default();\n    let sun = super::TimeOfDay::Sunset.sun();').replace(', &mut points)', ', sun, &mut points)')
p.write_text(s)
p=g/'shaders/common.wgsl'
s=p.read_text().replace('g.optics.x>.5 && g.canopy_origin.z<.5','g.optics.x>.5').replace('fn sunset()->bool{return g.atmosphere.y>.5;}\n','').replace('into canopy_origin.w. sunset() above stays the live gate for now.','into canopy_origin.w.').replace('const PERIOD_SUNSET_RIDGES=8u;','const PERIOD_SUNSET_RIDGES=8u;\nconst PERIOD_STRONG_WAVES=16u;').replace('fn late_fill()', 'fn sunset()->bool{return period_has(PERIOD_PURPLE_SKY);}\nfn late_fill()')
p.write_text(s)
p=g/'shaders/sun.wgsl'
s=p.read_text()
i=s.index(' // Reuse the actual map meshes')
j=s.index(' if dist>3250.',i)
s=s[:i]+' // All callers use scene rays. Economy and preview use district_shadow directly.\n'+s[j:]
s=s.replace('return mix(1.,cached,coverage);','return 1.;').replace('return mix(1.-.94*','return 1.-.94*').replace('3250.,dist)),cached,coverage);','3250.,dist));')
p.write_text(s)
p=g/'shaders/district.wgsl'
s=p.read_text().replace('sunset()', 'period_has(PERIOD_LIT_WATER)').replace('.107*g.atmosphere.y','select(0.,.107,period_has(PERIOD_LIT_WATER))')
p.write_text(s)
p=g/'shaders/reflections.wgsl'
p.write_text(p.read_text().replace('water && sunset()', 'water && period_has(PERIOD_SUNSET_RIDGES)'))
p=g/'shaders/scene.wgsl'
s=p.read_text()
s=s.replace('''    if sunset(){

       froth_color=vec3f(.50,.36,.51);
       if flow<.95 && depth<4.2 && dist<1960.{
          foam=max(foam,shore_wash(p.xz,depth,dist,1.,braid)*(1.-flow));
       }
    }''','''    if period_has(PERIOD_LIT_WATER) {froth_color=vec3f(.50,.36,.51);}
    if period_has(PERIOD_COAST_SPRAY) && flow<.95 && depth<4.2 && dist<1960. {
       foam=max(foam,shore_wash(p.xz,depth,dist,1.,braid)*(1.-flow));
    }''')
s=s.replace('if sunset(){\n    foam=', 'if period_has(PERIOD_COAST_SPRAY){\n    foam=')
lines=s.splitlines(True)
for i,l in enumerate(lines):
 if 'sunset()' not in l or 's.paint.w>.5' in l:continue
 bit='LIT_WATER'
 if any(x in l for x in ['swell(xz','let wind=', 'let jitter=','select(.15,.26,','let chop=']):bit='STRONG_WAVES'
 if '!sunset()' in l:bit='SUNSET_RIDGES'
 if 'depth<26.' in l:bit='COAST_SPRAY'
 lines[i]=l.replace('sunset()', 'period_has(PERIOD_'+bit+')')
p.write_text(''.join(lines))
p=g/'src/atlas.rs'
s=p.read_text().replace('let upscale = !economy && fx.is_some();', '''// Settled economy uses the light scene *and* spatial upscaling.
    // Keep the pre-existing direct economy preview while the camera moves.
    let upscale = !(preview && economy) && fx.is_some();''')
p.write_text(s)
p=Path('platform/Apple/FlightLab/Atlas.swift')
s=p.read_text().replace('!economy && output.width', '!(preview && economy) && output.width').replace('let target = !economy && engine.fxState', 'let target = engine.fxState').replace('economy ? "直出" : engine.fxState','engine.fxState').replace('省电 · 关闭 RT 和超分','省电 · 简易阴影 · 静止时尝试超分').replace('host.fxState == "FX 回退" && !economy && draft == nil','host.fxState == "FX 回退" && draft == nil')
p.write_text(s)
