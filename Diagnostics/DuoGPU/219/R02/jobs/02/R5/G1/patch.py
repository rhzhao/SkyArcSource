"""Duo R02 R5 / GP. Source transformations only. Import has no I/O."""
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
    return snapshot_edits() + source_edits() + upload_edits() + [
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
        if (!gp219 && args.windows(2).any(|a| a[0]=="--experiment219" && a[1]=="GP"))
            || (gp219 && (args.iter().filter(|a| a.as_str()=="--quality").count()!=1
                || !matches!(arg("--quality"),Some("1" | "2"))))
            || !super::gp219::configure(args, mode, gp219) {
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
            cmd.wait_until_completed();
            let folder = self.path.join("GP-East");
            let frame = super::gp219::Frame {
                serial: self.frames.len(), id: self.id, period: self.period,
                time: self.local, lib: self.sample218.library, nora: true, cold: false,
                run: &self.path,
            };
            frame.write(cmd, gp219, &folder.join(format!("frame-{:04}.gp219", frame.serial)), self.interrupted)?;
        }'''),
        ('trial.rs', '''        cmd.wait_until_completed();
        if cmd.status() != MTLCommandBufferStatus::Completed {
            return Err(io::Error::other("GPU readback failed"));''','''        cmd.wait_until_completed();
        if gp219.is_some() || super::gp219::active() {
            let cold = self.nora.is_none() && self.cursor == 0 && self.cold_photo.is_none();
            let frame = super::gp219::Frame {
                serial: self.frames.len(), id: self.id, period: self.period,
                time: self.local, lib: self.sample218.library, nora: self.nora.is_some(),
                cold, run: &self.path,
            };
            let dir=if cold { self.path.join("warmup") } else { self.path.clone() };
            let prefix=if frame.nora { "Nora-" } else { "" };
            frame.preflight(cmd,gp219,&dir.join(format!("{prefix}{:02}.gp219", self.id)),self.interrupted)?;
        }
        if cmd.status() != MTLCommandBufferStatus::Completed {
            return Err(io::Error::other("GPU readback failed"));'''),
        ('trial.rs', '        writer.finish()?;\n        if cold {', '''        writer.finish()?;
        if let Some(targets) = gp219 {
            let frame = super::gp219::Frame {
                serial: self.frames.len(), id: self.id, period: self.period,
                time: self.local, lib: self.sample218.library, nora: self.nora.is_some(),
                cold, run: &self.path,
            };
            frame.write(cmd, Some(targets), &dest.with_extension("gp219"), self.interrupted)?;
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
    extra = """        if let (Some(gp), Some(pipes)) = (gp219_pass, pipes.gp219.as_deref()) {
            #[cfg(any(target_os = "ios", test))]
            let mixed_night = eligible_night && self.night_town.is_some();
            #[cfg(not(any(target_os = "ios", test)))]
            let mixed_night = false;
            #[cfg(any(target_os = "ios", test))]
            let has_town = !mixed_night || self.gp219_night.is_some();
            #[cfg(not(any(target_os = "ios", test)))]
            let has_town = true;
            if has_town && !map && !v.map && !v.preview
                && !quad && !arc49 && hardware.is_some() && u.direction[3] == 0.
            {
                gp.snapshot(self.gp219_snapshot(&u, v, mixed_night));
                let mut u = u;
                u.direction[3] = 219.;
                let mut gp_poses = Vec::new();
                let mut gp_upload = super::render::Uploads::default();
                let sea = world::water::visible(&self.water,
                    Vec3::new(eye.x, -s.p.y, eye.z), &clip, cutoff);
                let e = begin_pass(cmd, "GP219 opaque", Some(&gp.primary), Some(&t.depth), false);
""" + ''.join('        '+line if line.strip() else line for line in draw.splitlines(True)) + """
                e.end_encoding();
                gp.replay_poses(gp_poses, traffic.map_or(0, |(_, n)| n));
            }
        }
"""
    # No additional draw in the normal pass. Reject an allocation mismatch
    # (including a missing car batch in both passes) before CPU readback.
    scene = one(scene, main, extra + main)
    key = '        if let Some((batch, n)) = traffic.filter(|_| night) {'
    return one(scene, key, """        if let Some(gp) = gp219_pass {
            let n = traffic.as_ref().map_or(0, |(_, n)| *n);
            #[cfg(any(target_os = "ios", test))]
            let mixed = eligible_night && self.night_town.is_some();
            #[cfg(not(any(target_os = "ios", test)))]
            let mixed = false;
            gp.confirm(cmd, self.gp219_snapshot(&u, v, mixed), &self.poses, n, &u, direct);
        }
""" + key)


def host_sources(files, g3=False, gc3=False):
    """In-memory version for the integrator and CPU-only fixture tests."""
    import runpy
    selector=runpy.run_path(str(Path(__file__).with_name('selector_policy.py')))['digest'](files['scene.rs'])
    files = dict(files)
    if 'g2_generation' in files['trace.rs'] or 'gb219' in files['trace.rs']:
        raise ValueError('G1 and G2 require isolated research clones')
    if 'gp219.rs' in files or 'mod gp219;' in files['mod.rs']:
        raise ValueError('GP219 already installed')
    for name, old, new in host_edits() + installed_edits():
        files[name] = one(files[name], old, new)
    # Two cfg(test) constructors in frozen 218 also initialize the receipt list.
    constructor='    let mut b = TraceBuilder {\n        classes: Default::default(),'
    if files['trace.rs'].count(constructor)!=2:
        raise ValueError('GP219 TraceBuilder fixture drift')
    files['trace.rs']=files['trace.rs'].replace(constructor,
        '    let mut b = TraceBuilder {\n        gp219_pages: Vec::new(),\n        classes: Default::default(),')
    files['scene.rs'] = replay(files['scene.rs'])
    scene=files['scene.rs']
    head,tail=scene.split('    fn encode_snapshot(')
    # prime_first is an unmeasured macOS pass. Never infer capture from Targets
    # inside bind: the measured request is already live during before/settle.
    signature='fn bind(&self, e: &Encoder, u: &Uniforms, targets: &Targets'
    head=one(head,signature+') {',signature+', gp: Option<&super::gp219::Targets>) {')
    head=one(head,'self.bind(e, &u, t);','self.bind(e, &u, t, None);')
    if tail.count('self.bind(e, &u, t);') != 2 or scene.count('self.bind(')!=4:
        raise ValueError('GP219 unexpected scene bind sites')
    tail=tail.replace('self.bind(e, &u, t);','self.bind(e, &u, t, gp219_pass);')
    tail=one(tail,'self.bind(e, &rev, t);','self.bind(e, &rev, t, gp219_pass);')
    site='e.set_fragment_texture(8, Some(&t.mirror));'
    if tail.count(site)!=2:
        raise ValueError('GP replay and main mirror attachment drift')
    files['scene.rs']=head+'    fn encode_snapshot('+tail.replace(site,site+
        '\n        if let Some(gp)=gp219_pass {gp.mirror_reader(&t.mirror);}')
    # The original main and its replay are now both present. Observe actual
    # submitted pages and draw ranges without advancing either iterator.
    scene=files['scene.rs']
    for slot,after in ((10,'let [x, y, w, h] = layer_crop(bounds, t.size);'),
                       (6,'triangle(e, &pipes.cloud, 3);'),(9,'e.set_render_pipeline_state(&pipes.foliage);')):
        pos=scene.index(after)
        source='self.inputs.bind(e);'
        at=scene.rindex(source,0,pos)
        if scene[at+len(source):pos].strip():
            raise ValueError('GP producer input changed')
        scene=scene[:at]+"""if let Some(gp)=gp219_pass {
                    gp.producer("""+str(slot)+""",&u,self.inputs.gp219_bind(e,true));
                } else { self.inputs.bind(e); }"""+scene[at+len(source):]
    for anchor,body in (('for (_, m) in &fine {', """if let Some(gp)=gp219_pass {
            gp.fine(serde_json::json!(fine.iter().map(|(tile,m)|
                (tile.id,m.gp219_input,m.gp219_packed,m.cut)).collect::<Vec<_>>()), self.grid.length());
        }
        for (_, m) in &fine {"""),
                        ('for i in sea {', """for i in sea {
            if let Some(gp)=gp219_pass {gp.sea(&i);}""")):
        if scene.count(anchor)!=2:
            raise ValueError('GP draw anchor drift '+anchor)
        scene=scene.replace(anchor,body)
    files['scene.rs']=one(scene,'"selection": [daylight, clear, nocturnal, mixed],',
        '"selector_sha256": "'+selector+'", "selection": [daylight, clear, nocturnal, mixed],')
    files['trial.rs'] = cold_route(files['trial.rs'])
    files['gp219.rs'] = Path(__file__).with_name('gp219.rs').read_text()
    if type(g3) is not bool or type(gc3) is not bool or gc3!=g3:
        raise ValueError('R5 only accepts g3=True and gc3=True together')
    if g3:
        variant = 'GC3'
        files['gp219.rs'] = one(files['gp219.rs'], 'const EXTRA: &[Plane] = &[];', extra_planes(variant))
        files['gp219.rs'] = one(files['gp219.rs'], 'const VARIANT: &str = "D";', f'const VARIANT: &str = "{variant}";')
        files['pipeline.rs'] = one(files['pipeline.rs'], '        let p = lab::pick(lib, a);',
            '        let p = super::gp219::pick(lib, lab::pick(lib, a));')
    return files


def apply(root: Path, g3=False, gc3=False):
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
    reject_foreign_arms(apple/'bench219')
    out = host_sources(files, g3, gc3)
    for name, body in out.items():
        (apple / name).write_text(body)
    return sorted(out)


def apply_hooks(root: Path):
    return apply(root)


DIAGNOSTICS = {
    'GC3': ('gc3','0d60f2a8e4e3d47e698d778be1fe552c133e5c49c116b7b3168454dbd926679a','c02e8899795e97b255f583152d7596518fd1f6bf71960be585e17cbdc837c234'),
}


def check_observation(value):
    """Additional invariants for the sealed, byte-pinned diagnostic inputs."""
    start=value.index('inline void g3_commit(')
    commit=value[start:value.index('\n}',start)+2]
    if (sha256(commit.encode()).hexdigest()!='b10d228b33098b069f0f69a56dd7cbf7ff4e37d816f87576abe8696e2155c377'
            or value.count('g3_commit(')!=2 or value.count('g3_commit(obs, winner, _e41.d);')!=1
            or value.count('G3Observation obs = {};')!=13 or value.count('obs =')!=13
            or value.count('= g3obs_flying(winner,')!=1 or value.count('= flying(')!=1
            or 'm3_' in value):
        raise ValueError('GP219 duplicate handling or original aircraft evaluation changed')


def pair_sources(variant='GC3'):
    """No import of another author's code at assembly. Rehydrate only from A1."""
    here = Path(__file__).resolve().parent
    if variant!='GC3':
        raise ValueError('R5 only supports GC3')
    stem, h1, h2 = DIAGNOSTICS[variant]
    def pinned(suffix, digest):
        data = (here/(stem+suffix)).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError('GP219 diagnostic adapter changed: '+stem)
        return json.loads(data)
    hashes, delta = pinned('.json',h1), pinned('_deltas.json',h2)
    if variant == 'GC3' and delta['adapter_sha256'] != PROBE:
        raise ValueError('GP219 GC3 creator mismatch')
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
            if ('g3_glass_ray(' in value or 'g3_air_shade(' in value or
                   value.count('g3_encode(obs,')!=24 or value.count('g3_commit(obs, winner, _e41.d);')!=1 or
                   value.count('= scene_ray(')!=2 or 'g3Unused' in value or
                   ('// duo219 R02 GC3 glass local' in value)!=(plane[0]=='G')):
                raise ValueError('GP219 GC3 glass routing drift')
            check_observation(value)
            seen.add(digest)
            yield plane,i,digest,value


def extra_planes(variant='GC3'):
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
        ('scene.rs','        if let (Some(layer), Some(bounds)) = (shock, mist) {','''        let gp219_pass = t.gp219.as_ref().filter(|gp| measured && gp.capturing(cmd));
        if let (Some(layer), Some(bounds)) = (shock, mist) {'''),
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


# Frozen R3/G3 outputs. No code from another job is executed during assembly.
PROBE = '8cceaeb3cdcbb1e464d8523fc5ff75eb90eee4103bbdcb37ea2d7528789d1a2b'


def reject_foreign_arms(root):
    """This diagnostic cannot be installed alongside a sealed formal G arm."""
    for arm in ('G','GS','GI','GC','GC3','GCS3','GH'):
        folder = root / arm
        if folder.is_symlink() or folder.exists():
            raise ValueError('GP219 refuses sealed or foreign arm ' + arm)


def source_edits():
    """All receipts come from live producer and binding sites. Never infer publication."""
    return [
        ('inputs.rs','pub(super) struct Inputs {','''pub(super) struct Inputs {
    gp219_catalog: Option<Box<super::gp219::Catalog>>,'''),
        ('inputs.rs','        let n = NOISE_SIDE;', '''        let mut gp219_textures = Vec::new();
        // Observe the actual texel slice, including generated and optional inputs.
        let mut upload = |d:&DeviceRef,name:&str,dim:[u32;2],fmt:MTLPixelFormat,
                          stride:usize,bytes:&[u8]| -> Result<Texture,String> {
            let out=super::inputs::upload(d,name,dim,fmt,stride,bytes)?;
            if super::gp219::active() {
                gp219_textures.push((super::gp219::object(&out),serde_json::json!([
                    name,dim,out.pixel_format() as u64,stride,bytes.len(),super::gp219::crc(bytes)
                ])));
            }
            Ok(out)
        };
        let n = NOISE_SIDE;'''),
        ('inputs.rs','        Ok(Self {\n            noise,','''        #[cfg(feature="arc49")]
        let paint49=upload(d,"Arc 49 paint",[2048;2],MTLPixelFormat::RGBA8Unorm,
            4,include_bytes!("../../assets/external-aircraft.rgba8"))?;
        let repeat=sampler(d,true);
        let shadow=sampler(d,false);
        let gp219_catalog=super::gp219::active().then(|| {
            use super::gp219::{Catalog,object,crc};
            Box::new(Catalog{textures:gp219_textures,samplers:[object(&repeat),object(&shadow)],
                grid:(object(&blocks),crc(cells))})
        });
        Ok(Self {
            gp219_catalog,
            noise,'''),
        ('inputs.rs','''            paint49: upload(d, "Arc 49 paint", [2048;2], MTLPixelFormat::RGBA8Unorm,
                4, include_bytes!("../../assets/external-aircraft.rgba8"))?,
            repeat: sampler(d, true),
            shadow: sampler(d, false),''','''            paint49,
            repeat,
            shadow,'''),
        ('inputs.rs','    pub fn bind(&self, enc: &RenderCommandEncoderRef) {','''    pub fn bind(&self, enc: &RenderCommandEncoderRef) {
        let _=self.gp219_bind(enc,false);
    }
    pub(super) fn gp219_bind(&self,enc:&RenderCommandEncoderRef,observe:bool)
        -> Option<serde_json::Value> {'''),
        ('inputs.rs','        for (i, s) in [(slot::REPEAT, &self.repeat), (slot::SHADOW, &self.shadow)] {',
         '''        let gp219_samplers=[(slot::REPEAT,&self.repeat),(slot::SHADOW,&self.shadow)];
        for (i,s) in gp219_samplers {'''),
        ('inputs.rs','        enc.set_fragment_buffer(slot::BLOCKS, Some(&self.blocks), 0);','''        enc.set_fragment_buffer(slot::BLOCKS, Some(&self.blocks), 0);
        if !observe {return None;}
        self.gp219_catalog.as_ref()?.lookup(&textures,&gp219_samplers,&self.blocks)'''),
        ('trace.rs','pub(super) struct TraceBuilder {','''pub(super) struct TraceBuilder {
    gp219_pages: Vec<(bool,[u32;3])>,'''),
        ('trace.rs','            classes: Default::default(),','''            gp219_pages: Vec::new(),
            classes: Default::default(),'''),
        ('trace.rs','    pub fn add(&mut self, m: &crate::world::Mesh, terrain: bool) {','''    pub fn add(&mut self, m: &crate::world::Mesh, terrain: bool) {
        if super::gp219::active() {self.gp219_pages.push((terrain,super::gp219::mesh(m)));}'''),
        ('trace.rs','            stamp["vehicle"] = serde_json::json!(jets[0].gp219_input);','''            stamp["vehicle"] = serde_json::json!(jets[0].gp219_input);
            stamp["vehicle_triangles"]=serde_json::json!(jets[0].rays.triangles());
            stamp["proxy"]=serde_json::json!(super::gp219::mesh(&proxies[0]));
            stamp["pages"]=serde_json::json!(self.gp219_pages);
            stamp["indexed"]=serde_json::json!(self.cap>=7_500_000);'''),
        ('trace.rs','    pub fn triangles(&self) -> usize {','''    pub(super) fn gp219_binding(&self, quad:bool,arc49:bool,sizes:[u32;3]) -> Option<serde_json::Value> {
        if quad || arc49 {return None;}
        let stamp=self.gp219_stamp.as_ref()?;
        let plane=self.vehicle(quad,arc49);
        Some(serde_json::json!({
            "generation":stamp["generation"], "sizes20":sizes,
            "scene2":self.rays.triangles(),"colors3":self.surfaces.length(),
            "relief5":self.terrain.triangles(),"vehicle6":plane.rays.triangles(),
            "paint7":plane.paint.length(),"vehicle_input":plane.gp219_input
        }))
    }
    pub fn triangles(&self) -> usize {'''),
        ('scene.rs','        send(e, u);\n        self.inputs.bind(e);\n        for (slot, t) in [','''        send(e, u);
        let samples=self.inputs.gp219_bind(e,gp.is_some());
        let textures=['''),
        ('scene.rs','''        ] {
            e.set_fragment_texture(slot, Some(t));
        }
        self.bind_rays(e, u);
    }
    fn bind_rays(&self, e: &Encoder, u: &Uniforms) {''','''        ];
        for (slot,t) in textures { e.set_fragment_texture(slot,Some(t)); }
        let sizes=self.bind_rays(e,u);
        if let Some(gp)=gp {
            let rays=self.rt.as_ref().filter(|_|u.optics[0]>0.5)
                .and_then(|(_,r)|r.gp219_binding(u.flap[3]>0.5,u.seat[2]< -5.0,sizes));
            gp.bind(u,samples,&textures,rays);
        }
    }
    fn bind_rays(&self, e: &Encoder, u: &Uniforms) -> [u32;3] {'''),
        ('scene.rs','        e.set_vertex_bytes(20, 12, sizes.as_ptr().cast());','''        e.set_vertex_bytes(20, 12, sizes.as_ptr().cast());
        sizes'''),
        ('scene.rs','            let e = pass("Condensation", Some(layer), None);','''            let e = pass("Condensation", Some(layer), None);
            if let Some(gp)=gp219_pass {gp.produced(cmd,measured,10,layer);}'''),
        ('scene.rs','        let e = pass("Cloud volume", Some(&t.cloud), None);','''        let e = pass("Cloud volume", Some(&t.cloud), None);
        if let Some(gp)=gp219_pass {gp.produced(cmd,measured,6,&t.cloud);}'''),
        ('scene.rs','                gp.observe_pass(cmd, trace, &u, false);','''                gp.produced(cmd,measured,5,self.jet_depth(&u));
                gp.observe_pass(cmd, trace, &u, false);'''),
        ('scene.rs','                gp.observe_pass(cmd, trace, &rev, true);','''                gp.produced(cmd,measured,8,&t.mirror);
                gp.observe_pass(cmd, trace, &rev, true);'''),
        ('scene.rs','                self.gp219_leaf = self.gp219_leaf_inputs(&key);','''                if let Some(gp)=gp219_pass {gp.produced(cmd,measured,9,&self.foliage);}
                    self.gp219_leaf = self.gp219_leaf_inputs(&key);'''),
        ('scene.rs','    gp219_world: [u32; 5],','''    gp219_world: [u32; 5],
    gp219_sources: Option<Box<serde_json::Value>>,'''),
        ('scene.rs','        let raster = Programs::new(d, false)?;', '''        let gp219_sources=super::gp219::active().then(|| {
            use super::gp219::crc;
            let models=crate::traffic::for_map(true).models.iter().map(|m|
                [m.vertices.len() as u64,crc(m.vertices) as u64,
                 m.triangles.len() as u64,crc(m.triangles) as u64]).collect::<Vec<_>>();
            Box::new(serde_json::json!({
                "water":[water.len(),indices.len(),crc(&indices) as usize],
                "cars":models,"block_count":block_count,
                "lights":beacons.as_ref().map_or(0,|b|b.length()),
                "trees":avenues.as_ref().map_or(0,|b|b.length()),
                "sun_channels":suns.map(|v| v.to_array().map(f32::to_bits))
            }))
        });
        let raster = Programs::new(d, false)?;'''),
        ('scene.rs','            gp219_world,\n            gp219_leaf: None,','''            gp219_world,
            gp219_sources,
            gp219_leaf: None,'''),
        ('scene.rs','        let trace = self.rt.as_ref()?.1.gp219_stamp.as_deref()?;','''        let trace = self.rt.as_ref()?.1.gp219_stamp.as_deref()?;
        let mut sources = self.gp219_sources.as_deref()?.clone();'''),
        ('scene.rs','        let city = self.city.iter().map(|m| m.gp219_input).collect::<Vec<_>>();','''        let city = self.city.iter().map(|m| m.gp219_input).collect::<Vec<_>>();
        let mut pages=self.city.iter().skip(1).map(|m|(false,m.gp219_input)).collect::<Vec<_>>();
        pages.push((false,self.city.first()?.gp219_input));
        pages.push((true,self.land.gp219_input));
        if trace["pages"]!=serde_json::json!(pages) ||
            trace["proxy"]!=serde_json::json!(jet.proxy.gp219_input) {return None;}
        let mut resident=self.stream.active.iter().map(|(k,m)| (*k,m.gp219_packed)).collect::<Vec<_>>();
        resident.sort_unstable_by_key(|p|p.0);
        sources["packed"]=serde_json::json!({
            "city":self.city.iter().map(|m|m.gp219_packed).collect::<Vec<_>>(),
            "land":self.land.gp219_packed,"active":resident,
            "aircraft":[jet.jet.gp219_packed,jet.mid.gp219_packed,jet.proxy.gp219_packed,
                        jet.outfit.gp219_packed,jet.deck.gp219_packed]
        });'''),
        ('scene.rs','            "foliage": leaves,','''            "sources":sources, "foliage": leaves,'''),
    ]

def upload_edits():
    """Hash actual encoded vertices/indices as they are written, with no buffer readback."""
    return [
        ('geometry.rs','    pub(super) gp219_input: [u32; 3],','''    pub(super) gp219_input: [u32; 3],
    pub(super) gp219_packed: [u64; 6],'''),
        ('geometry.rs','    convert: impl Fn(&S) -> T,','''    convert: impl Fn(&S) -> T,
    gp219_out: &mut u32,'''),
        ('geometry.rs','        return store(d, &[0_u32]);','''        *gp219_out=super::gp219::crc(&[0u32]);
        return store(d, &[0_u32]);'''),
        ('geometry.rs','''    for (i, v) in input.iter().enumerate() {
        unsafe {
            ptr.add(i).write_unaligned(convert(v));
        }
    }
    Ok(dst)''','''    let mut digest=super::gp219::active().then(flate2::Crc::new);
    for (i, v) in input.iter().enumerate() {
        let packed=convert(v);
        if let Some(crc)=&mut digest {crc.update(bytemuck::bytes_of(&packed));}
        unsafe {
            ptr.add(i).write_unaligned(packed);
        }
    }
    if let Some(crc)=digest {*gp219_out=crc.sum();}
    Ok(dst)'''),
        ('geometry.rs','        let v = if facade {','''        let (mut gp_v,mut gp_i)=(0u32,0u32);
        let v = if facade {'''),
        ('geometry.rs','pack(d, &m.vertices, FacadeVertex::encode)?','pack(d,&m.vertices,FacadeVertex::encode,&mut gp_v)?'),
        ('geometry.rs','pack(d, &m.vertices, SurveyVertex::quantize)?','pack(d,&m.vertices,SurveyVertex::quantize,&mut gp_v)?'),
        ('geometry.rs','            store(d, &m.vertices)?','''            gp_v=if m.vertices.is_empty(){super::gp219::crc(&[0u32])}else{gp219_input[0]};
            store(d, &m.vertices)?'''),
        ('geometry.rs','pack(d, &m.indices, |&i| i as u16)?','pack(d,&m.indices,|&i| i as u16,&mut gp_i)?'),
        ('geometry.rs','            (store(d, &m.indices)?, MTLIndexType::UInt32)','''            gp_i=if m.indices.is_empty(){super::gp219::crc(&[0u32])}else{gp219_input[1]};
            (store(d, &m.indices)?, MTLIndexType::UInt32)'''),
        ('geometry.rs','            gp219_input,\n            v,','''            gp219_input,
            gp219_packed: [v.length(),gp_v as u64,i.length(),gp_i as u64,
                if index_type==MTLIndexType::UInt16 {2} else {4},facade as u64],
            v,'''),
    ]

def installed_edits():
    """Compare what was actually installed by Renderer with each consuming pass."""
    return [
        ('render.rs','                    self.scene = Some(s);','''                    self.scene = Some(s);
                    if super::gp219::active() {
                        if let Some(scene)=self.scene.as_mut() {scene.gp219_install();}
                    }'''),
        ('scene.rs','    gp219_sources: Option<Box<serde_json::Value>>,','''    gp219_sources: Option<Box<serde_json::Value>>,
    gp219_installed: Option<Box<serde_json::Value>>,'''),
        ('scene.rs','            gp219_sources,\n            gp219_leaf: None,','''            gp219_sources,
            gp219_installed: None,
            gp219_leaf: None,'''),
        ('scene.rs','    fn gp219_leaf_inputs(&self, key: &LeafKey)', '''    // This receipt is made at the pending-channel hand-off. It identifies
    // this immutable Scene only. Streamed pages and per-command products
    // have a separate observation at consumption, never a fake shared ID.
    fn gp219_static(&self) -> Option<serde_json::Value> {
        let jet=self.fleet.first()?;
        let trace=self.rt.as_ref()?.1.gp219_stamp.as_deref()?;
        let city=self.city.iter().map(|m|(m.gp219_input,m.gp219_packed)).collect::<Vec<_>>();
        let assets=self.gp219_sources.as_deref()?;
        let images=self.inputs.gp219_uploaded()?;
        let fleet=[&jet.jet,&jet.mid,&jet.proxy,&jet.outfit,&jet.deck]
            .map(|m| (m.gp219_input,m.gp219_packed));
        Some(serde_json::json!({
            "trace":trace,"world":self.gp219_world,"city":city,
            "land":[self.land.gp219_input,self.land.gp219_packed],"aircraft":fleet,
            "assets":assets,
            "images":images
        }))
    }
    pub(super) fn gp219_install(&mut self) {
        let Ok(lab)=serde_json::from_str::<serde_json::Value>(&super::lab218::meta_json()) else {return;};
        self.gp219_installed=self.gp219_static().map(|objects|Box::new(serde_json::json!({
            "content":lab["content"],"resources":lab["resources"],
            "site":"Renderer.pending.try_recv","serial":super::gp219::generation(),"objects":objects
        })));
    }
    fn gp219_leaf_inputs(&self, key: &LeafKey)'''),
        ('inputs.rs','    pub fn bind(&self, enc: &RenderCommandEncoderRef) {','''    pub(super) fn gp219_uploaded(&self) -> Option<serde_json::Value> {
        let catalog=self.gp219_catalog.as_deref()?;
        Some(serde_json::json!({
            "textures":catalog.textures.iter().map(|(_,v)|v).collect::<Vec<_>>(),
            "blocks":[self.blocks.length(),catalog.grid.1 as u64]
        }))
    }
    pub fn bind(&self, enc: &RenderCommandEncoderRef) {'''),
        ('scene.rs','        let mut sources = self.gp219_sources.as_deref()?.clone();','''        let mut sources = self.gp219_sources.as_deref()?.clone();
        let installed=self.gp219_installed.as_deref()?;
        if installed["serial"].as_u64().unwrap_or(0)==0 ||
            installed["objects"]!=self.gp219_static()? {return None;}
        sources["installed"]=installed.clone();'''),
        ('scene.rs','                self.bind_rays(e, &u);','''                let sizes=self.bind_rays(e,&u);
                if let (Some(gp),Some((_,trace)))=(gp219_pass,hardware) {
                    gp.shadow_ray(trace.gp219_binding(u.flap[3]>0.5,u.seat[2]< -5.0,sizes));
                }'''),
        ('trial.rs','"--experiment218" | "--meter-recover" | "--diag219" | "--v3-proof" | "--v3-hiz"',
         '"--experiment218" | "--meter-recover" | "--diag219" | "--v3-proof" | "--v3-hiz" | "--dynamic219"'),
    ]
