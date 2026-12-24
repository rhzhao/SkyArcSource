"""Build 219 R02 / GP. Source transformations only. Import has no I/O."""
from hashlib import sha256
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
DIGESTS = (
    '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
    '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
)

# Independent of material code. Each field follows an actual execution edge.
# The low byte is reserved for the receiver. Counts saturate only at 15.
HEADER = """// duo219 GP219-v1: reuse the original color(0) in a diagnostic-only replay.
struct GP219 { uint bits; uint winner; uint candidates; float weight; };
inline metal::float4 gp219_pack(thread const GP219& gp, float mode, metal::float4 color) {
    if (mode != 219.0f) return color;
    uint flags = 0xd0000000u | gp.bits | (gp.winner << 19u) | (gp.candidates << 24u);
    // The high nibble keeps the bit pattern finite and normal in RG32Float.
    return metal::float4(as_type<float>(flags), gp.weight, 0.0f, 1.0f);
}

"""
CHAIN = ('reflectedHit', 'city_query', 'city_ray', 'scene_ray', 'water_radiance',
         'city_reflection', 'facade_glass', 'district_paving', 'kovik_surface',
         'night_scene', 'hills', 'landscape')
# The secondary draw stops immediately after sky. Transparent draws neither
# write depth nor label the underlying receiver. Mirror callers still pass an
# empty thread-local value, but never encode it in their outputs.
PSO = {'air':'air_vs', 'skin':'air_vs', 'deck':'deck_vs', 'facade':'facade_vs',
       'land':'land_vs', 'town':'settlement_vs', 'ridge':'ridge_vs', 'sea':'sea_vs',
       'grove':'grove_vs', 'sky':'sky_vs', 'traffic':'traffic_vs'}
FRAG = {key: {'land':'terrain', 'town':'land', 'grove':'tree'}.get(key,key)+'_fs' for key in PSO}
MIRROR = ('mirror_ridge_fs','mirror_land_fs','facade_clip_fs')


def one(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f'GP219 anchor count {s.count(old)} for {old[:100]!r}')
    return s.replace(old, new)


def instrument(s):
    def after(key, code):
        nonlocal s
        s = one(s, key, key + '\n' + code)

    def before(key, code):
        nonlocal s
        s = one(s, key, code + '\n' + key)

    # The fast opaque hit, narrow reset and final ID are separate observations.
    before('    auto hit = opaque.intersect(r, nativeScene);', '    gp.bits |= 1u << 11u;')
    before('    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);',
           '    gp.bits |= 1u << 12u;')
    after('    query.reset(r, nativeScene, params);', '    gp.bits |= 1u << 13u;')
    after('    while (query.next()) {', '        gp.candidates = metal::min(15u, gp.candidates + 1u);')
    before('    return metal::float2(closest, float(index));',
           '    if (index != hit.primitive_id) gp.bits |= 1u << 14u;')
    before('    CityHit _e49 = surface_hit(_e39.x, ray_3, _e44);', '    gp.bits |= 1u << 15u;')

    # Scene entry, NOT a prediction based on a material ID or a pane mask.
    before('    float _e21 = g.canopy_origin.z;', '    gp.bits |= 1u << 10u;')
    after('        hit_3 = _e25;', '''        if (_e25.weight > 0.0f) {
            gp.bits |= 1u << 18u;
            gp.winner = 1u;
        }''')
    after('        if (_e43.d < limit_6) {', '            gp.bits |= 1u << 16u; gp.winner = 2u;')
    before('        metal::float2 _e72 = reliefHit(p_20,', '        gp.bits |= 1u << 17u;')
    after('            hit_3 = _e89;', '            gp.winner = 3u;')
    # Exact scalar consumed by the environment mix, after extinction AND fade.
    for rgb, var, fade, dist in (('background', '_e41', '3200.0', 'dist_15'),
                                 ('_e9', '_e38', '3900.0', 'dist_4')):
        expr = f'{var}.weight * (1.0 - metal::smoothstep(2350.0, {fade}, {dist}))'
        before(f'    return metal::mix({rgb}, {var}.rgb, {expr});', f'    gp.weight = {expr};')
    before('    metal::float3 _e28 = window_sky(p_41,', '    gp.bits |= 1u << 9u;')
    before('    metal::float3 _e9 = sky_from(p_21,', '    gp.bits |= 1u << 8u;')
    before('        metal::float3 _e483 = window_sky(p_42,',
           '''        gp.bits |= uint(k_6) | (1u << 8u);
        if (mask_1 > 0.025f) gp.bits |= 1u << 22u;''')
    after('        if ((a_8.w - k_6) > 0.3125) {', '            gp.bits |= 1u << 21u;')
    after('    if (k_6 == 31.0) {', '        gp.bits |= 31u;')
    after('    if (k_5 == 59.0) {', '        gp.bits |= 59u;')
    after('if (((material_1 == 32.0) || (material_1 == 37.0)) || (material_1 == 63.0)) {',
          '                                        gp.bits |= uint(material_1);')
    before('                                    metal::float3 _e2314 = sky_from(p_72,',
           '                                    gp.bits |= 49u | (1u << 8u);')
    before('                                    float k_10 = s_22.paint.w;',
           '                                    gp.bits |= 100u;')
    before('                                            metal::float3 _e2665 = window_sky(p_72,',
           '                                            gp.bits |= 1u << 8u;')
    before('                                                metal::float3 _e2852 = facade_glass(p_72,',
           '                                                gp.bits |= 108u;')
    # Still lake paint.x == 0. Rapids and flowing part-7 water are separate.
    before('        metal::float3 _e656 = water_radiance(p_72,',
           '        gp.bits |= (s_22.paint.w > 0.5f ? 120u : (s_22.paint.x > 0.0f ? 119u : 7u));')
    before('    metal::float3 reflection = metal::float3(0.0);', '    gp.bits |= 118u;')
    after('        coverage = _e1079.weight * (1.0 - metal::smoothstep(2350.0, 3900.0, dist_17));',
          '        gp.weight = coverage;')

    # Night uses room lights rather than the day glass path. Only water calls
    # city_ray directly here. Preserve its separate limit and gain.
    after('    float k_8 = metal::rint(s_20.paint.w);', '''    gp.bits |= 1u << 23u;
    if (s_20.part == 3.5f && (k_8 == 32.f || k_8 == 37.f || k_8 == 63.f ||
        k_8 == 49.f || k_8 == 59.f ||
        (k_8 >= 1.f && k_8 <= 5.f && metal::abs(n_26.y) < 0.58f))) gp.bits |= uint(k_8);''')
    after('    if ((s_20.part == 7.0) || ((s_20.part == 3.5) && (k_8 == 31.0))) {',
          '''        gp.bits |= (s_20.part == 3.5f ? 31u :
            (s_20.paint.w > 0.5f ? 120u : (s_20.paint.x > 0.0f ? 119u : 7u)));''')
    before('        CityHit _e308 = city_ray(p_59', '        gp.bits |= 1u << 10u;')
    before('        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);',
           '''        gp.bits |= 1u << 16u; gp.winner = 2u;
        gp.weight = strength * (1.0 - metal::smoothstep(550.0, 850.0, _e308.d));''')
    return s


def transform(src: str, mode='on') -> str:
    if mode == 'off':
        return src
    if mode not in ('split', 'on') or 'GP219' in src or sha256(src.encode()).hexdigest() not in DIGESTS:
        raise ValueError('GP219 needs one unmodified frozen 218 RT library and on/split/off')
    s = instrument(src) if mode == 'on' else src
    # Only thread-local arguments. The non-reflection callers consume no tag
    # and must not contaminate landscape's values (notably town_sun).
    s = one(s, '__attribute__((noinline)) metal::float2 reflectedHit(',
            HEADER + '__attribute__((noinline)) metal::float2 reflectedHit(')
    for name in CHAIN:
        s = one(s, f' {name}(\n', f' {name}(\n    thread GP219& gp,\n')
    for name in CHAIN:
        key = '= ' + name + '('
        if not s.count(key):
            raise ValueError('GP219 missing callers of ' + name)
        s = s.replace(key, key + 'gp, ')
    for start in ('CityHit _e60 = city_query(gp, p_24', 'CityHit _e41 = city_ray(gp, o_4',
                  'CityHit _e446 = city_ray(gp, origin_1'):
        s = one(s, start, 'GP219 gpUnused = {};\n    ' + start.replace('(gp,', '(gpUnused,'))
    for name in (*FRAG.values(), *MIRROR):
        key = f'fragment {name}Output {name}(\n'
        if s.count(key) != 1:
            raise ValueError('GP219 missing ' + name)
        pos = s.index('\n) {\n', s.index(key)) + 5
        end = s.index('\n}', pos)
        body = s[pos:end]
        if name not in MIRROR:
            ret = 'return ' + name + 'Output { '
            lines = [line for line in body.splitlines() if ret in line]
            if not lines:
                raise ValueError('GP219 no output ' + name)
            for line in lines:
                if not line.endswith(' };'):
                    raise ValueError('GP219 unexpected return ' + line)
                expr = line.split(ret)[1][:-3]
                new = line.replace(ret + expr, ret + 'gp219_pack(gp, g.direction.w, ' + expr + ')')
                body = one(body, line, new)
        s = s[:pos] + '    GP219 gp = {};\n' + body + s[end:]
    return s


def host_edits():
    """Install after I2 and C03. No independent selection or alternate shader compilation."""
    return [
        ('mod.rs', 'mod lab218;', 'mod lab218;\nmod gp219;'),
        ('pipeline.rs', 'pub(super) struct Programs {', """#[derive(Clone)]
pub(super) struct Programs {
    pub(super) gp219: Option<Box<Programs>>,"""),
        ('pipeline.rs', '    let p = RenderPipelineDescriptor::new();', """    make219(d, lib, vs, fs, alpha, false)
}
fn make219(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, probe: bool)
    -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();"""),
        ('pipeline.rs', '        a.set_pixel_format(if matches!(fs, "cloud_fs" | "shock_fs") {',
         """        a.set_pixel_format(if probe {
            super::gp219::FORMAT
        } else if matches!(fs, "cloud_fs" | "shock_fs") {"""),
        ('pipeline.rs', '        Ok(Self {\n            air: pipe("air_vs", "air_fs")?,',
         """        let mut result = Self {
            gp219: None,
            air: pipe("air_vs", "air_fs")?,"""),
        ('pipeline.rs', '            post: make(d, &post, "vs", "fs", false)?,\n        })',
         """            post: make(d, &post, "vs", "fs", false)?,
        };
        if rt && matches!(super::lab218::arm(), super::lab218::Arm::GP)
            && src.contains("struct GP219 {")
        {
            // Same selected library object, no independent compile or AS.
            let mut raw = result.clone();
""" + ''.join(f'            raw.{k} = make219(d, &shader, "{vs}", "{FRAG[k]}", false, true)?;\n'
                  for k,vs in PSO.items()) + """            result.gp219 = Some(Box::new(raw));
        }
        Ok(result)"""),
        ('scene.rs', 'pub(super) struct Targets {', """pub(super) struct Targets {
    pub(super) gp219: Option<super::gp219::Targets>,"""),
        ('scene.rs', '            image: texture(d, size, COLOR, false)?,', """            gp219: super::gp219::Targets::new(d, size)?,
            image: texture(d, size, COLOR, false)?,"""),
        ('render.rs', '            scene.encode(\n                &self.d,', """            if let Some(gp) = &s.targets.gp219 {
                gp.request(trial.as_ref().is_some_and(|t| t.wants_gp219()));
            }
            scene.encode(
                &self.d,"""),
        ('trial.rs', '    fn capture(&self) -> bool {', """    pub(super) fn wants_gp219(&self) -> bool {
        !self.interrupted && (self.capture() ||
            (self.gp219_east && (550..580).contains(&(self.frames.len()+1))))
    }
    fn capture(&self) -> bool {"""),
        ('render.rs', 't.save_photo(cmd)', 't.save_photo(cmd, s.targets.gp219.as_ref())'),
        ('trial.rs', '    picture: Option<Texture>,', '    picture: Option<Texture>,\n    gp219_east: bool,'),
        ('trial.rs', '            picture: None,', '''            picture: None,
            gp219_east: gp219 && mode == "nora-photos"
                && args.iter().any(|a| a == "--gp219-east-window"),'''),
        ('trial.rs', '        let mode = arg("--duo")?;', '''        let mode = arg("--duo")?;
        // GP219 is never an arm for timing, stages, meters or gameplay.
        let gp219 = arg("--experiment219") == Some("GP")
            && args.iter().filter(|a| a.as_str() == "--experiment219").count() == 1;
        if gp219 && (!matches!(mode, "photos" | "nora-photos")
            || args.iter().filter(|a| a.as_str() == "--duo").count() != 1
            || args.iter().any(|a| matches!(a.as_str(), "--rt-off" | "--meter" | "--verify"))) {
            eprintln!("Duo save error GP219 requires an RT photo trial");
            return None;
        }'''),
        ('trial.rs', '        if nora.is_some() {\n            if let Err(e) = fs::create_dir_all(path.parent()?)',
         '        if gp219 || nora.is_some() {\n            if let Err(e) = fs::create_dir_all(path.parent()?)'),
        ('trial.rs', '    pub fn save_photo(&mut self, cmd: &CommandBufferRef) -> io::Result<()> {',
         '''    pub fn save_photo(&mut self, cmd: &CommandBufferRef,
        gp219: Option<&super::gp219::Targets>) -> io::Result<()> {
        // The existing Nora-04 pair occupies serial 565. Optional raw-only
        // rows cover the other 29 east-bank poses, never change photo IDs.
        if self.gp219_east && self.picture.is_none() && !self.interrupted
            && (550..580).contains(&self.frames.len())
        {
            let targets = gp219.ok_or_else(|| io::Error::other("GP219 missing target"))?;
            cmd.wait_until_completed();
            let folder = self.path.join("GP-East");
            fs::create_dir_all(&folder)?;
            let frame = super::gp219::Frame {
                serial: self.frames.len(), id: self.id, period: self.period,
                time: self.local, lib: self.sample218.library, nora: true, cold: false,
                run: &self.path,
            };
            frame.write(cmd, targets, &folder.join(format!("frame-{:04}.gp219", frame.serial)))?;
        }'''),
        ('trial.rs', '        writer.finish()?;\n        if cold {', '''        writer.finish()?;
        if let Some(targets) = gp219 {
            if self.interrupted {
                return Err(io::Error::other("GP219 interrupted capture"));
            }
            let frame = super::gp219::Frame {
                serial: self.frames.len(), id: self.id, period: self.period,
                time: self.local, lib: self.sample218.library, nora: self.nora.is_some(),
                cold, run: &self.path,
            };
            frame.write(cmd, targets, &dest.with_extension("gp219"))?;
        }
        if cold {'''),
    ]


def replay(scene):
    """Clone exactly the opaque submissions of 218. No stale snapshot, queue,
    second stream advance, shadow work, AA/FX, blending, or mirror redraw."""
    base = (D/'baseline/src218/graphics/src/apple/scene.rs').read_text()
    if sha256(base.encode()).hexdigest() != '8a3f7a177bdb756bd42ed8cdd4945bd27b75303938ca0fc7313d3ce1910004cc':
        raise ValueError('GP219 scene baseline drift')
    main = '        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));'
    start = base.index(main) + len(main)
    town = base.index('        let town = &pipes.town;', start)
    traffic = base.index('        let traffic = if map {', town)
    city = base.rindex('        for m in &self.city {', town, traffic)
    lights = base.index('        if let Some((batch, n)) = traffic.filter', traffic)
    grove = base.index('        e.set_render_pipeline_state(&pipes.grove);', lights)
    end = base.index('        if let Some(b) = &self.beacons', grove)
    for a,b in ((start,town),(traffic,lights),(grove,end)):
        if base[a:b] not in scene:
            raise ValueError('GP219 opaque submission drift')
    if '// V219 city end' not in scene:
        raise ValueError('GP219 requires V1 baseline path')
    # In GP, V1 submits the exact original full city subset.
    normal = lambda t: ' '.join(t.split())
    if normal(base[city:traffic]) not in normal(scene[scene.index(main):]):
        raise ValueError('GP219 city submission drift')
    draw = (base[start:town] + '        let town = &pipes.town;\n' +
            base[city:lights] + base[grove:end])
    draw = one(draw, '&mut self.poses,', '&mut gp_poses,')
    draw = one(draw, '&mut self.car_upload,', '&mut gp_upload,')
    # Only the GP scratch copy of direction.w changes. The renderer always
    # initializes it to zero. This field has no other reader in opaque paths.
    extra = """        if let (Some(gp), Some(pipes)) = (&t.gp219, pipes.gp219.as_deref()) {
            #[cfg(any(target_os = "ios", test))]
            let mixed_night = eligible_night && self.night_town.is_some();
            #[cfg(not(any(target_os = "ios", test)))]
            let mixed_night = false;
            if gp.requested.get() && measured && !mixed_night && !map && !v.map && !v.preview
                && !quad && !arc49 && hardware.is_some() && u.direction[3] == 0.
            {
                let mut u = u;
                u.direction[3] = 219.;
                let mut gp_poses = Vec::new();
                let mut gp_upload = super::render::Uploads::default();
                let sea = world::water::visible(&self.water,
                    Vec3::new(eye.x, -s.p.y, eye.z), &clip, cutoff);
                let e = begin_pass(cmd, "GP219 opaque", Some(&gp.primary), Some(&t.depth), false);
""" + ''.join('        '+line if line.strip() else line for line in draw.splitlines(True)) + """
                e.end_encoding();
                if gp_poses.len() as u64 == traffic.map_or(0, |(_, n)| n) {
                    gp.poses.set(Some(gp_poses));
                }
            }
        }
"""
    # No additional draw in the normal pass. Reject an allocation mismatch
    # (including a missing car batch in both passes) before CPU readback.
    scene = one(scene, main, extra + main)
    key = '        if let Some((batch, n)) = traffic.filter(|_| night) {'
    return one(scene, key, """        if let Some(gp) = &t.gp219 {
            let n = traffic.as_ref().map_or(0, |(_, n)| *n);
            gp.ready.set(measured && gp.requested.get() && self.poses.len() as u64 == n
                && gp.poses.take().is_some_and(|poses| poses == self.poses));
        }
""" + key)


def host_sources(files):
    """In-memory version for the integrator and CPU-only fixture tests."""
    files = dict(files)
    if 'gp219.rs' in files or 'mod gp219;' in files['mod.rs']:
        raise ValueError('GP219 already installed')
    for name, old, new in host_edits():
        files[name] = one(files[name], old, new)
    files['scene.rs'] = replay(files['scene.rs'])
    files['gp219.rs'] = Path(__file__).with_name('gp219.rs').read_text()
    return files


def apply(root: Path):
    """Host hooks only. The caller assembles all five transform(on) libraries first."""
    root = Path(root).resolve(strict=True)
    if D / 'work' not in root.parents or (D / 'work').resolve() != D / 'work':
        raise ValueError('GP219 requires a private clone below D/work')
    apple = root / 'graphics/src/apple'
    for name in LIBS:
        file = name + '.metal'
        msl = apple / 'bench219/GP' / file
        if msl.resolve() != msl or msl.read_text() != transform((D/'baseline/A1'/file).read_text()):
            raise ValueError('GP219: missing or stale library ' + file)
    names = sorted({edit[0] for edit in host_edits()})
    for name in names + ['gp219.rs']:
        path = apple / name
        if path.resolve() != path or path.is_symlink() or (path.exists() and
                (path.stat().st_nlink != 1 or name == 'gp219.rs')):
            raise ValueError(f'GP219 unsafe or pre-existing file {name}')
    files = {name: (apple / name).read_text() for name in names}
    if 'fn lib_origin(' not in (apple/'lab218.rs').read_text():
        raise ValueError('Install C03 before GP219')
    out = host_sources(files)
    for name, body in out.items():
        (apple / name).write_text(body)
    return sorted(out)


def apply_hooks(root: Path):
    return apply(root)
