"""Build 219 R02 / GP. Source transformations only. Import has no I/O."""
from hashlib import sha256
from pathlib import Path
import json

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
DIGESTS = (
    '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
    '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
)

PASS = (
    '37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd',
    '799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9',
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
    if (s_20.part == 1.0f && n_26.y < 0.7f) gp.bits |= 100u;
    if (s_20.part == 8.0f) gp.bits |= 108u;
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
    digest = sha256(src.encode()).hexdigest()
    if mode not in ('off','split','on') or digest not in DIGESTS + PASS:
        raise ValueError('GP219 needs one unmodified frozen 218 library and on/split/off')
    if mode == 'off' or digest in PASS:
        return src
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
        # Excluded from the ray denominator, but still real depth winners.
        if mode == 'on' and name in ('deck_fs','air_fs','skin_fs'):
            body = f"    gp.bits = {121 if name == 'deck_fs' else 122}u;\n" + body
        s = s[:pos] + '    GP219 gp = {};\n' + body + s[end:]
    return s


def host_edits():
    """Install after I2 and C03. No independent selection or alternate shader compilation."""
    return snapshot_edits() + [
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
            && super::gp219::shader(src)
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
                gp.request(cmd, trial.as_ref().is_some_and(|t| t.wants_gp219()));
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
        if !super::gp219::configure(args, mode, gp219) {
            eprintln!("Duo save error GP219 invalid or unavailable diagnostic plane");
            return None;
        }
        if gp219 && (!matches!(mode, "photos" | "nora-photos")
            || args.iter().filter(|a| a.as_str() == "--duo").count() != 1
            || args.iter().any(|a| matches!(a.as_str(), "--rt-off" | "--meter" | "--verify" | "--verify-tour" |
                "--map" | "--drone" | "--arc49" | "--full-mirror" | "--mist-test" | "--photo-weather" |
                "--experiment218" | "--meter-recover" | "--diag219" | "--v3-proof" | "--v3-hiz"))) {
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
    draw = (base[start:town] + '''        let town = &pipes.town;
        #[cfg(any(target_os = "ios", test))]
        let town = if mixed_night {
            self.gp219_night.as_ref().expect("GP219 checked paired town")
        } else {
            town
        };
''' +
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
            #[cfg(any(target_os = "ios", test))]
            let has_town = !mixed_night || self.gp219_night.is_some();
            #[cfg(not(any(target_os = "ios", test)))]
            let has_town = true;
            if gp.requested.get() && measured && has_town && !map && !v.map && !v.preview
                && !quad && !arc49 && hardware.is_some() && u.direction[3] == 0.
            {
                gp.before.set(self.gp219_snapshot(&u, v, mixed_night));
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
            if measured && gp.requested.get() {
                #[cfg(any(target_os = "ios", test))]
                let mixed = eligible_night && self.night_town.is_some();
                #[cfg(not(any(target_os = "ios", test)))]
                let mixed = false;
                gp.confirm(cmd, self.gp219_snapshot(&u, v, mixed), &self.poses, n, &u, direct);
            }
        }
""" + key)


def host_sources(files, g3=False, gi=False):
    """In-memory version for the integrator and CPU-only fixture tests."""
    files = dict(files)
    if 'gp219.rs' in files or 'mod gp219;' in files['mod.rs']:
        raise ValueError('GP219 already installed')
    for name, old, new in host_edits():
        files[name] = one(files[name], old, new)
    files['scene.rs'] = replay(files['scene.rs'])
    files['trial.rs'] = cold_route(files['trial.rs'])
    files['gp219.rs'] = Path(__file__).with_name('gp219.rs').read_text()
    if type(g3) is not bool or type(gi) is not bool or (gi and not g3):
        raise ValueError('GP219 GI requires g3=True and gi=True')
    if g3:
        variant = 'GI' if gi else 'G'
        files['gp219.rs'] = one(files['gp219.rs'], 'const EXTRA: &[Plane] = &[];', extra_planes(variant))
        files['gp219.rs'] = one(files['gp219.rs'], 'const VARIANT: &str = "D";', f'const VARIANT: &str = "{variant}";')
        files['pipeline.rs'] = one(files['pipeline.rs'], '        let p = lab::pick(lib, a);',
            '        let p = super::gp219::pick(lib, lab::pick(lib, a));')
    return files


def apply(root: Path, g3=False, gi=False):
    """Host hooks only. The caller assembles all five transform(on) libraries first."""
    root = Path(root).absolute()
    if root.resolve(strict=True) != root:
        raise ValueError('GP219 refuses a linked root')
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
    if any(k not in (apple/'lab218.rs').read_text() for k in ('fn lib_origin(', 'fn partial(', 'fn seal(')):
        raise ValueError('Install C03 before GP219')
    if gi:
        reject_foreign_arms(apple/'bench219')
    out = host_sources(files, g3, gi)
    for name, body in out.items():
        (apple / name).write_text(body)
    return sorted(out)


def apply_hooks(root: Path):
    return apply(root)


DIAGNOSTICS = {
    'G': ('g3','e90770eedd818dbdb56a882682eab0769c216c924624c4828237d4ffafa41884',
          '74bb4ac8f22aaf0d2b9e5746013106057e87f86a4787bdcb16b0fdf559880e1d'),
    'GI': ('gi','67406e9268279472ba5ea6cf12cab04763502311b99ccee8fc6ed6b19a28bab0',
           'f0472bd6157693b39eb949937644ddc38b2815c0392da0ef6d6a64806af1647e'),
}


def pair_sources(variant='G'):
    """No import of another author's code at assembly. Rehydrate only from A1."""
    here = Path(__file__).resolve().parent
    stem, h1, h2 = DIAGNOSTICS[variant]
    def pinned(suffix, digest):
        data = (here/(stem+suffix)).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError('GP219 diagnostic adapter changed: '+stem)
        return json.loads(data)
    hashes, delta = pinned('.json',h1), pinned('_deltas.json',h2)
    if variant == 'GI' and delta['adapter_sha256'] != INPLACE:
        raise ValueError('GP219 GI creator mismatch')
    if set(hashes) != {'A-E','G-E','A-C','G-C'}:
        raise ValueError('GP219 invalid diagnostic set')
    seen = set()
    for i, name in enumerate(LIBS, 1):
        src = (D/'baseline/A1'/(name+'.metal')).read_text()
        if sha256(src.encode()).hexdigest() != DIGESTS[i-1]:
            raise ValueError('GP219 frozen A1 changed')
        for plane, expected in hashes.items():
            lines = src.splitlines(True)
            for lo, hi, key in reversed(delta['edits'][plane][str(i)]):
                lines[lo:hi] = [delta['lines'][key]]
            value = ''.join(lines)
            digest = sha256(value.encode()).hexdigest()
            if (digest != expected[str(i)] or digest in seen or '"###' in value or
                    'struct G3Observation {' not in value or 'mode != 219.0f' not in value):
                raise ValueError(f'GP219 G3 plane collision or drift {name} {plane}')
            if variant == 'GI' and (value.count('scene_ray(')!=4 or 'g3_glass_ray(' in value or
                    value.count('= scene_ray(g3Unused, ')!=2 or value.count('= scene_ray(obs, ')!=1 or
                    value.count('g3_encode(obs,')!=24):
                raise ValueError('GP219 GI glass routing drift')
            seen.add(digest)
            yield plane,i,digest,value


def extra_planes(variant='G'):
    # Embed exactly the bytes that were hashed. C03 still compiles only the
    # active source and records its Pick. No extra bench219 slot or file lookup.
    return 'const EXTRA: &[Plane] = &[\n' + ''.join(
        f'    ("{mode}",{i},"{digest}",r###"{src}"###),\n'
        for mode,i,digest,src in pair_sources(variant)) + '];'


def cold_route(trial):
    # Same I2 schema as the steady rows. Cold was popped, so a cold capture
    # may be the only row available. Save the matching route for A as well.
    start = trial.index('        let mut ext = io::BufWriter::new(fs::File::create(self.path.join("route218.csv"))?);')
    end = trial.index('        ext.flush()?;', start) + len('        ext.flush()?;')
    original = trial[start:end]
    cold = one(original, 'self.path.join("route218.csv")','self.path.join("warmup/route218.csv")')
    cold = one(cold, 'self.frames.iter().enumerate()', 'std::iter::once(row).enumerate()')
    return one(trial, original, '''        if let Some(row) = &self.cold_photo {
''' + ''.join('    '+l for l in cold.splitlines(True)) + '\n        }\n' + original)


def snapshot_edits():
    # These values are attached to the actual resource owners. No spatial
    # filtering, no AS, index, shading or lifetime changes. GP is opt-in.
    return [
        ('geometry.rs','pub(super) struct Geometry {','''pub(super) struct Geometry {
    pub(super) gp219_input: [u32; 3],'''),
        ('geometry.rs','        let count = m.vertices.len();','''        let gp219_input = super::gp219::mesh(&m);
        let count = m.vertices.len();'''),
        ('geometry.rs','        Ok(Self {\n            v,\n            i,','''        Ok(Self {
            gp219_input,
            v,
            i,'''),
        ('trace.rs','pub(super) struct Trace {','''pub(super) struct Trace {
    pub(super) gp219_stamp: Option<Box<serde_json::Value>>,'''),
        ('trace.rs','struct Vehicle {','''struct Vehicle {
    gp219_input: [u32; 2],'''),
        ('trace.rs','        Ok(Self { rays, paint })','''        let gp219_input = if super::gp219::active() {
            [super::gp219::crc(&store.points), super::gp219::crc(&store.surfaces)]
        } else { [0; 2] };
        Ok(Self { rays, paint, gp219_input })'''),
        ('trace.rs','        let points = concatenate(' ,'''        let gp219_stamp = super::gp219::active().then(|| {
            use super::gp219::crc;
            // The indexed desktop path uses the survey vertices (land in the
            // image stamp). Mobile uses the final expanded position array.
            let city = self.classes.iter().map(|c| (c.len(), crc(&c.points), crc(&c.surfaces)))
                .collect::<Vec<_>>();
            serde_json::json!({
                "generation": super::gp219::generation(),
                "city": city, "terrain": [count as u64, crc(&self.terrain) as u64, crc(&self.indices) as u64],
            })
        });
        let points = concatenate('''),
        ('trace.rs','        Ok(Trace {\n            rays,','''        let gp219_stamp = gp219_stamp.map(|mut stamp| {
            stamp["vehicle"] = serde_json::json!(jets[0].gp219_input);
            Box::new(stamp)
        });
        Ok(Trace {
            gp219_stamp,
            rays,'''),
        ('scene.rs','        if !map && direct {','''        let gp219_pass = t.gp219.as_ref().filter(|gp| measured && gp.requested.get());
        if !map && direct {'''),
        ('scene.rs','            if let Some(solar) = &pipes.solar {','''            if let (Some(gp), Some((_, trace))) = (gp219_pass, hardware) {
                gp.observe_pass(cmd, trace, &u, false);
            }
            if let Some(solar) = &pipes.solar {'''),
        ('scene.rs','            self.bind(e, &rev, t);','''            self.bind(e, &rev, t);
            if let (Some(gp), Some((_, trace))) = (gp219_pass, hardware) {
                gp.observe_pass(cmd, trace, &rev, true);
            }'''),
        ('scene.rs','                self.leaves = Some(key);','''                if t.gp219.is_some() {
                    self.gp219_leaf = self.gp219_leaf_inputs(&key);
                }
                self.leaves = Some(key);'''),
        ('scene.rs','    night_town: Option<RenderPipelineState>,','''    night_town: Option<RenderPipelineState>,
    #[cfg(any(target_os = "ios", test))]
    gp219_night: Option<RenderPipelineState>,
    gp219_leaf: Option<Box<serde_json::Value>>,
    gp219_world: [u32; 5],'''),
        ('scene.rs','        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));','''        let mut gp219_world = [0; 5];
        if super::gp219::active() {
            gp219_world[0] = super::gp219::crc(&city.lights);
            gp219_world[1] = super::gp219::crc(&city.street_trees);
        }
        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));'''),
        ('scene.rs','        let inputs = Inputs::new(d, heights, &ridge, &blocks)?;','''        if super::gp219::active() {
            gp219_world[2] = super::gp219::crc(heights);
            gp219_world[3] = super::gp219::crc(&ridge);
            gp219_world[4] = super::gp219::crc(&blocks);
        }
        let inputs = Inputs::new(d, heights, &ridge, &blocks)?;'''),
        ('scene.rs','                    let old = Programs::night_town(d).map_err(|error| {',
                    '                    let old = Programs::night_pair219(d).map_err(|error| {'),
        ('scene.rs','        let daylight = rt.as_ref().and_then(|_| {','''        #[cfg(any(target_os = "ios", test))]
        let (night_town, gp219_night) = match night_town {
            Some((primary, replay)) => (Some(primary), replay),
            None => (None, None),
        };
        let daylight = rt.as_ref().and_then(|_| {'''),
        ('scene.rs','            night_town,\n            inputs,','''            night_town,
            #[cfg(any(target_os = "ios", test))]
            gp219_night,
            gp219_world,
            gp219_leaf: None,
            inputs,'''),
        ('pipeline.rs','    pub(super) fn night_town(d: &DeviceRef) -> Result<Pipe, String> {','''    #[allow(dead_code)]
    pub(super) fn night_town(d: &DeviceRef) -> Result<Pipe, String> {
        Self::night_pair219(d).map(|pair| pair.0)
    }
    #[cfg(any(target_os = "ios", test))]
    pub(super) fn night_pair219(d: &DeviceRef) -> Result<(Pipe, Option<Pipe>), String> {'''),
        ('pipeline.rs','            make(d, &shader, "settlement_vs", "land_fs", false)','''            let primary = make(d, &shader, "settlement_vs", "land_fs", false)?;
            let raw = if super::gp219::active() && super::gp219::shader(source) {
                Some(make219(d, &shader, "settlement_vs", "land_fs", false, true)?)
            } else { None };
            Ok((primary, raw))'''),
        ('scene.rs','    fn encode_snapshot(','''    fn gp219_leaf_inputs(&self, key: &LeafKey) -> Option<Box<serde_json::Value>> {
        let mut casters = Vec::new();
        for tile in &self.land.tiles {
            if key.contains(tile.id) {
                casters.push((tile.id, self.stream.active.get(&tile.id)?.gp219_input));
            }
        }
        Some(Box::new(serde_json::json!({
            "center": key.center.map(f32::to_bits), "clear": key.clear,
            "specialized": key.specialized, "trees": self.gp219_world[1], "casters": casters
        })))
    }

    fn gp219_snapshot(&self, u: &Uniforms, v: &View, mixed: bool) -> Option<serde_json::Value> {
        let trace = self.rt.as_ref()?.1.gp219_stamp.as_deref()?;
        let jet = self.fleet.first()?;
        if u.direction[3] != 0. || u.flap[3] > 0.5 || u.seat[2] < -5.0 || u.optics[0] <= 0.5 {
            return None;
        }
        let mut active = self.stream.active.iter().map(|(key, m)| (*key, m.gp219_input)).collect::<Vec<_>>();
        active.sort_unstable_by_key(|p| p.0);
        let city = self.city.iter().map(|m| m.gp219_input).collect::<Vec<_>>();
        let globals: &[u32] = bytemuck::cast_slice(std::slice::from_ref(u));
        let lib = self.experiment218.library;
        let time = view_time(v);
        let daylight = self.daylight.is_some() && use_daylight(time, v, true, true, u);
        let clear = self.clear_dusk.is_some() && use_clear_dusk(daylight, time, u);
        #[cfg(any(target_os = "ios", test))]
        let nocturnal = self.nocturnal.is_some() && use_night_town(time, v.quality, true, true, u);
        #[cfg(not(any(target_os = "ios", test)))]
        let nocturnal = false;
        let selected = if nocturnal { 4 } else if clear { 3 } else if daylight { 2 } else { 1 };
        if lib != selected { return None; }
        let leaves = if time.direct_sun() {
            let key = self.leaves.as_ref()?;
            let current = self.gp219_leaf_inputs(key)?;
            if key.time != time || key.center != u.leaf_center || key.specialized != daylight ||
                key.clear != clear || self.gp219_leaf.as_ref()? != &current { return None; }
            Some(current)
        } else { None };
        Some(serde_json::json!({
            "foliage": leaves,
            "selection": [daylight, clear, nocturnal, mixed],
            "trace": trace, "world": self.gp219_world, "city": city, "land": self.land.gp219_input,
            "active": active, "aircraft": [jet.jet.gp219_input, jet.mid.gp219_input, jet.proxy.gp219_input,
                jet.outfit.gp219_input, jet.deck.gp219_input],
            "globals": globals, "camera": v.camera, "quality": v.quality, "period": v.period,
            "library": lib, "town": if mixed { 5 } else { lib }, "planar": self.planar_encoded,
            "uploads": self.stream.uploaded,
        }))
    }

    fn encode_snapshot('''),
    ]


# Derived from R2/G3/inplace.py. Do not import a mutable candidate at assembly.
INPLACE = '256146fcd1f1c0ecaa676e264117d6fd8bcd593cf69e31b5eb44a3e4620be216'
GI_FORMAL = {
    'G': (
        '9b4514a6a5357a6fb99032fa830d0ed70485f4f2ff7fe6465bc806c244b9c9b4',
        '2b6c0efab3850c431a35392545906abbcbfbbe59f41cb28fa26fa9e22b255baf',
        '359e333e1993661b6499a3352bfc728b0c78aee754fd8ddc0e9270bd49d42918',
        'deb6f7cf73467936c6c001f0c275365a433df0029ef68b8b598c7b32332009d1',
        'ab57f4bd8134843e0da0635b963912084db8536415a8c14604a1d4aa3f43cacb',
    ),
    'GS': (
        '2a6396e42d071c66bdb3fa00cf69f0f02f82fe7035b0223adc460c4518ebba5b',
        '82bbe8712382538fb5dbf2bab133885db6c4d4574970baa257f00c736cb15e17',
        '3d54ed28d8a8282f125ba64e58c52c465a1d634ab01a059443fe65e551f70641',
        'eb2a383cf866a84bd90283f2b030617d96c081b848b404dbef2099bdb2abc259',
        '3fc8e73ebd065cb43019fd3ebc2ecbff7a0ef0dcaf6aabbb7776199867b32ef7',
    ),
}


def reject_foreign_arms(root):
    """Absent formal slots are fine. Only the pinned in-place family may coexist."""
    for arm, hashes in GI_FORMAL.items():
        folder = root / arm
        if folder.is_symlink():
            raise ValueError('GP219 linked arm ' + arm)
        for name, digest in zip(LIBS, hashes):
            file = folder / (name+'.metal')
            if file.is_symlink() or (file.exists() and sha256(file.read_bytes()).hexdigest()!=digest):
                raise ValueError('GP219 GI refuses previous G/GS or unknown source: '+str(file))
