//! Compile the same surveyed materials as Dev to MSL on the build host.
//! Replace the intersection providers *before* parsing. Never ship the Dev
//! traversal functions, even in a pipeline compiled for a device without RT.
use naga::back::msl;
use std::{fs, path::PathBuf};

fn shader(name: &str) -> String {
    let path = format!("shaders/{name}.wgsl");
    println!("cargo:rerun-if-changed={path}");
    fs::read_to_string(path).unwrap()
}
fn section<'a>(s: &'a str, start: &str, end: &str) -> &'a str {
    let tail = &s[s.find(start).unwrap_or_else(|| panic!("missing {start}"))..];
    &tail[..tail.find(end).unwrap_or_else(|| panic!("missing {end}"))]
}
fn scene(rt: bool) -> String {
    scene_with(rt, None)
}
fn scene_with(rt: bool, scene_wgsl: Option<&str>) -> String {
    let city = shader("city_rays");
    let sun = shader("sun");
    let reflections = shader("reflections");
    let mut source = String::new();
    for name in ["waves", "common", "radiance", "grove"] {
        source.push_str(&shader(name));
    }
    source.push_str(&city[..city.find("fn city_query(").unwrap()]);
    source.push_str(&city[city.find("fn building_light(").unwrap()..]);
    source.push_str(section(
        &reflections,
        "@group(0) @binding(9)",
        "fn flight_hit(",
    ));
    source.push_str(section(&sun, "fn fuselage_sun(", "fn ridge_eclipse("));
    source.push_str(section(&sun, "fn crown_angle(", "fn crown_sun("));
    if rt {
        source.push_str(r#"
 @group(0) @binding(15) var<uniform> nativeScene:vec4f;
 @group(0) @binding(11) var<storage,read> surfaceColors:array<vec4f>;
 @group(0) @binding(12) var<uniform> nativeRelief:vec4f;
 @group(0) @binding(13) var<uniform> nativeVehicle:vec4f;
 @group(0) @binding(14) var<storage,read> vehicleColors:array<vec4f>;
 fn nativeAny(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeScene.xy;}
 fn reliefHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeRelief.xy;}
 fn airHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeVehicle.xy;}
 fn vehiclePaint(index:f32)->vec4f{return vehicleColors[18u+u32(index)];}
 fn vehicleBox(i:u32)->vec4f{return vehicleColors[i];}
 fn reflectedHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeScene.xy;}
 fn nativeHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{
   return nativeScene.xy;
 }
 fn material(index:f32)->vec4f{return surfaceColors[u32(index)];}
 "#);
    } else {
        source.push_str(r#"
 fn nativeHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}
 fn reflectedHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}
 fn material(index:f32)->vec4f{return vec4f(0.);}
 fn nativeAny(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}
 fn reliefHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}
 fn airHit(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}
 fn vehiclePaint(index:f32)->vec4f{return vec4f(0.);}
 fn vehicleBox(i:u32)->vec4f{return vec4f(0.);}
 "#);
    }
    // Reuse the exact pose and material equations. Every local-space
    // intersection is supplied by the aircraft acceleration structure.
    if rt {
        source.push_str(
            section(&sun, "@fragment fn solar_depth(", "// A local receiver")
                .replace(
                    "best=flight_hit(id,a,b,b,best,false);",
                    "best=air_intersection(id,a,b,b,best,true);",
                )
                .as_str(),
        );
    }
    source.push_str(
        section(
            &reflections,
            "fn flying(",
            "// Traverse the actual elevation",
        )
        .replace(
            "best=flight_hit(id,a,b,l,best,false);",
            "best=air_intersection(id,a,b,l,best,false);",
        )
        .as_str(),
    );
    source.push_str(include_str!("src/apple/lighting.wgsl"));
    source.push_str(section(
        &reflections,
        "let h=p+hi*r;",
        "    }\n    if t>=best.d",
    ));
    source.push_str("}\n");
    for name in [
        "district", "vapour", "air", "scene", "traffic", "spray", "deck",
    ] {
        if name == "scene" {
            if let Some(custom) = scene_wgsl {
                source.push_str(custom);
                continue;
            }
        }
        source.push_str(&shader(name));
    }
    source.push_str(&shader("facade"));
    source.push_str(include_str!("src/apple/condensation.wgsl"));
    let mist_entry = "@fragment fn mist_fs(input:Quad)->MistPixel{";
    assert!(source.contains(mist_entry));
    source = source.replace(
        mist_entry,
        &format!("{mist_entry} if g.leaf_center.w>.5 {{return shock_pixel(input);}}"),
    );
    // Only in the cockpit or when drawing exterior accessories can a
    // fragment discard. Leave those on air_fs. For opaque skins this lets
    // the tiler reject hidden surfaces before evaluating the 3D mist.
    let skin = section(
        &source,
        "@fragment fn air_fs(",
        "// Draw the outside canopy",
    );
    let solid = skin
        .lines()
        .filter(|line| {
            !(line
                .trim_start()
                .starts_with("if !at_night() && (abs(s.paint.w-10.)")
                || line
                    .trim_start()
                    .starts_with("if g.seat.w>.5 && g.origin.w<.5 && (glass ||"))
        })
        .collect::<Vec<_>>()
        .join("\n")
        .replace("fn air_fs(", "fn skin_fs(");
    assert_eq!(skin.matches("discard;").count(), 2);
    assert!(!solid.contains("discard"));
    source.push_str(&solid);
    source.push_str(r#"
 @vertex fn covered_vs(@location(0) rect:vec4f, @builtin(vertex_index) i:u32)->@builtin(position) vec4f{
    let p=select(rect.xy,rect.zw,corner(i)>vec2f(0.));
    return vec4f(p,1.,1.);
 }
 @fragment fn covered_fs()->@location(0) vec4f{return vec4f(0.,0.,0.,0.);}
 "#);
    // Naga flattens the trail struct and the following sample into one
    // stage_in struct. Give the second set unique Metal member names.
    for word in ["anchor", "track", "flow"] {
        for prefix in [
            "@location(3) ",
            "@location(4) ",
            "@location(5) ",
            &format!("prev.{word},"),
        ] {
            let original = format!("{prefix}{word}:vec4f");
            if source.contains(&original) {
                source = source.replace(&original, &format!("{prefix}next_{word}:vec4f"));
            }
        }
        source = source.replace(
            &format!("prev.{word},{word},"),
            &format!("prev.{word},next_{word},"),
        );
    }
    source = source.replace(
        "if anchor.w-prev.anchor.w",
        "if next_anchor.w-prev.anchor.w",
    );
    for (from,to) in [
 ("let packed=u32(blocks[cell.x+768u*cell.y].w);", "let limits=u32(blocks[cell.x+768u*cell.y].z);let packed=select(limits>>12u,limits&4095u,g.sun.w>.5);"),
 ("let reflectedSky=city_reflection(p,n,paneRay,footprint,window_sky(p,paneRay,light*vis*sat(dot(n,g.sun.xyz))));", "var reflectedSky=vec3f(0.); if window>0. {reflectedSky=city_reflection(p,n,paneRay,footprint,window_sky(p,paneRay,light*vis*sat(dot(n,g.sun.xyz))));}"),
 ("parallel_field:vec4f,", "parallel_field:vec4f, leaf_center:vec4f,"),
 ("arrayLength(&blocks)", "u32(g.canopy_origin.x)"),
 ("let layers=select(c.yw,c.xz,g.sun.w>.5);","let layers=vec2f(periodShade(p,select(c.y,c.x,g.sun.w>.5)),select(c.w,c.z,g.sun.w>.5));"),
 ("let shade=select(fract(v.c.w)*2.,floor(v.c.w)/255.,g.sun.w>.5);","let shade=periodShade(v.p,select(fract(v.c.w)*2.,floor(v.c.w)/255.,g.sun.w>.5));"),
 ("select(v.c.y,v.c.x,g.sun.w>.5)","periodShade(v.p,select(v.c.y,v.c.x,g.sun.w>.5))"),
 ("flight_hit(6u,g.origin.xyz+s.p,rayIn,g.sun.xyz,Bounce(depth/max(.42,-rayIn.y)+.24,vec3f(0.),0.),false)", "reefHit(g.origin.xyz+s.p,rayIn,depth/max(.42,-rayIn.y)+.24)")
 ]{assert!(source.contains(from),"shader interface drift: {from}");source=source.replace(from,to);}
    // These two vertex streams already guarantee a constant material
    // family. Fold unrelated shader branches without changing interpolation.
    source.push_str(
        r#"
 @fragment fn facade_fs(s:Surface)->@location(0) vec4f{
    var f=s;f.part=3.5;return landscape(f);
 }
 @fragment fn facade_clip_fs(s:Surface)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. {discard;}
    var f=s;f.part=3.5;return landscape(f);
 }
 @fragment fn terrain_fs(s:Surface)->@location(0) vec4f{
    var f=s;f.part=0.;return landscape(f);
 }
 "#,
    );
    source
}
fn compile(source: &str, rt: bool) -> String {
    let module = naga::front::wgsl::parse_str(source)
        .unwrap_or_else(|e| panic!("{}", e.emit_to_string(source)));
    let info = naga::valid::Validator::new(
        naga::valid::ValidationFlags::all(),
        naga::valid::Capabilities::empty(),
    )
    .validate(&module)
    .unwrap_or_else(|e| panic!("{}", e.emit_to_string(source)));
    let mut options = msl::Options {
        lang_version: (2, 4),
        fake_missing_bindings: false,
        ..Default::default()
    };
    let mut resources = msl::EntryPointResources {
        sizes_buffer: Some(20),
        ..Default::default()
    };
    for (_, var) in module.global_variables.iter() {
        let Some(key) = &var.binding else { continue };
        let mut dest = msl::BindTarget::default();
        let name = var.name.as_deref().unwrap();
        match name {
            "g" => dest.buffer = Some(1),
            "nativeScene" => dest.buffer = Some(2),
            "surfaceColors" => dest.buffer = Some(3),
            "blocks" => dest.buffer = Some(4),
            "nativeRelief" => dest.buffer = Some(5),
            "nativeVehicle" => dest.buffer = Some(6),
            "vehicleColors" => dest.buffer = Some(7),
            "repeat_samp" | "linear_sampler" => {
                dest.sampler = Some(msl::BindSamplerTarget::Resource(0))
            }
            "shadow_sampler" => dest.sampler = Some(msl::BindSamplerTarget::Resource(1)),
            "frame_tex" => dest.texture = Some(0),
            _ => {
                dest.texture = Some(
                    [
                        "noise_tex",
                        "height_tex",
                        "letters",
                        "grove_atlas",
                        "ridge_mask",
                        "shadow_tex",
                        "sky_volume",
                        "district_depth",
                        "reflected",
                        "leafDepth",
                        "shock_layer",
                        "twilight_map",
                        "reserved_texture12",
                        "vessel_depth",
                    ]
                    .iter()
                    .position(|&s| s == name)
                    .unwrap_or_else(|| panic!("unknown binding {name}")) as u8,
                )
            }
        }
        resources.resources.insert(key.clone(), dest);
    }
    for entry in &module.entry_points {
        options
            .per_entry_point_map
            .insert(entry.name.clone(), resources.clone());
    }
    let (mut out, ti) = msl::write_string(
        &module,
        &info,
        &options,
        &msl::PipelineOptions {
            vertex_pulling_transform: false,
            ..Default::default()
        },
    )
    .unwrap();
    for (ep, actual) in module.entry_points.iter().zip(ti.entry_point_names) {
        assert_eq!(ep.name, actual.unwrap());
    }
    if rt {
        for (symbol, query) in [
            ("nativeScene", "nativeHit"),
            ("nativeScene", "reflectedHit"),
            ("nativeRelief", "reliefHit"),
            ("nativeVehicle", "airHit"),
            ("nativeScene", "nativeAny"),
        ] {
            let ty = format!("constant metal::float4& {symbol}");
            if !query.ends_with("Any") && query != "reflectedHit" {
                assert!(out.contains(&ty), "native argument {symbol} was removed");
            }
            out = out.replace(
                &ty,
                &format!("metal::raytracing::primitive_acceleration_structure {symbol}"),
            );
            let start = out.find(&format!(" {query}(")).unwrap();
            let body = start + out[start..].find('{').unwrap() + 1;
            let end = body + out[body..].find('}').unwrap();
            // Naga globally uniquifies argument identifiers. Take their names
            // from the actual declaration, so adding another pass cannot silently
            // change a suffix in a function binding.
            let signature = &out[start + query.len() + 2..body - 1];
            let args = signature
                .split(')')
                .next()
                .unwrap()
                .split(',')
                .map(|arg| arg.split_whitespace().last().unwrap())
                .collect::<Vec<_>>();
            assert_eq!(args.len(), 5);
            assert_eq!(args[4], symbol);
            let mut implementation = if query == "reflectedHit" {
                include_str!("src/apple/reflected_hit.metal")
            } else {
                include_str!("src/apple/intersection.metal")
            }.to_string();
            if query.ends_with("Any") {
                implementation = implementation.replace(
                    "auto hit = tracer.intersect",
                    "tracer.accept_any_intersection(true);\n    auto hit = tracer.intersect",
                );
            }
            for (key, value) in [
                "rayStart",
                "rayVector",
                "rayBound",
                "rayBias",
                "nativeScene",
            ]
            .into_iter()
            .zip(args)
            {
                implementation = implementation.replace(key, value);
            }
            out.replace_range(body..end, &implementation);
            if query == "reflectedHit" {
                let head = out[..start].rfind('\n').unwrap() + 1;
                out.insert_str(head, "__attribute__((noinline)) ");
            }
        }
        out.insert_str(0, "#include <metal_raytracing>\n");
    }

    out
}
const DETAIL_FN: &str = "fn detail_sun(p:vec3f,dist:f32)->f32{\n";
const DETAIL_RAY: &str = " let t=nativeAny(p+sun*.017,sun,select(190.,495.,field),select(.07,.58,field));\n";
/// True only where no triangle of `nativeScene` can lie on the ray. Otherwise the ray is traced.
const DETAIL_CLEAR: &str = "fn detail_clear(p:vec3f)->bool{
 // p.xz just inside 24576 can round to 49152 here, which is cell 768. Test the cell itself.
 let cell=floor((p.xz+24576.)/64.);
 if !(all(cell>=vec2f(0.)) && all(cell<=vec2f(767.))) {return false;}
 let limits=u32(blocks[u32(cell.x)+768u*u32(cell.y)].z);
 let bound=select(limits>>12u,limits&4095u,g.sun.w>.5);
 // 4095 marks the map edge, where a caster outside the grid may be in reach.
 if bound==4095u {return false;}
 return p.y>=f32(bound)-8.;
}
";
/// Candidate text for pick240.rs. `split`: `facade_fs` runs the facade materials in their own
/// function, common groups first, same formulas. `bound`: `detail_sun` first reads the 64 m
/// bound that `sun_bounds` packs from the hardware triangles.
fn source240(source: &str, split: bool, bound: bool) -> String {
    let mut out = source.to_string();
    if bound {
        for (old, new) in [
            (DETAIL_FN, [DETAIL_CLEAR, DETAIL_FN].concat()),
            (DETAIL_RAY, [" if detail_clear(p) {return 1.;}\n", DETAIL_RAY].concat()),
        ] {
            assert_eq!(out.matches(old).count(), 1, "detail anchor: {old}");
            out = out.replacen(old, &new, 1);
        }
    }
    if !split {
        return out;
    }
    const ENTRY: &str = "fn landscape(s:Surface)->vec4f{";
    const FACADE: &str = " }else if s.part==3.5{\n";
    const NEXT: &str = " }else if s.part<1.5&&n.y<.7{\n";
    const MATERIAL: &str = "    let material=round(s.paint.w);\n";
    const KOVIK: &str = "    if material>=54. && material<=60. {\n";
    const WALL: &str = "    if (s.paint.w>=38. && s.paint.w<=45.) || material==64. {\n";
    const METAL: &str = "    // Facade metals and shadow-box liners have no masonry joints.\n";
    const PAVING: &str = "    c=district_paving(s.paint,p,footprint,n,light*vis);\n";
    let land = section(&out, ENTRY, "\n}\n").to_string();
    for marker in [ENTRY, FACADE, NEXT, MATERIAL, KOVIK, WALL, METAL, PAVING] {
        assert_eq!(land.matches(marker).count(), 1, "facade: {marker}");
    }
    let from = land.find(FACADE).unwrap() + FACADE.len();
    let to = land.find(NEXT).unwrap();
    let branch = &land[from..to];
    let at = |marker: &str| branch.find(marker).expect("facade order");
    let cut = [at(MATERIAL), at(KOVIK), at(WALL), at(METAL), at(PAVING)];
    assert!(cut.windows(2).all(|w| w[0] < w[1]));
    // Exact tags 47, 49, 51, 52 and 53, then the four groups that need a rounded tag of 32 or
    // more. All tests are mutually exclusive, so their order does not change the choice.
    let forward = [
        "    if s.paint.w>=47. && s.paint.w<=53. {\n",
        &branch[..cut[0]],
        "    }\n",
        MATERIAL,
        "    if material>=32. {\n",
        &branch[cut[3]..cut[4]],
        &branch[cut[2]..cut[3]],
        &branch[cut[1]..cut[2]],
        "    }\n",
        &branch[cut[4]..],
    ]
    .concat();
    let mut body = String::new();
    let mut rest = forward.as_str();
    let mut exits = 0;
    while let Some(i) = rest.find("return ") {
        let end = i + rest[i..].find(';').expect("facade return");
        body.push_str(&rest[..i]);
        body.push_str("return FacadeOut(");
        body.push_str(&rest[i + "return ".len()..end]);
        body.push_str(",true);");
        rest = &rest[end + 1..];
        exits += 1;
    }
    body.push_str(rest);
    assert_eq!(exits, 9, "facade exits");
    let common = [
        &land[..from],
        "    let facade=facade_forward(s,p,n,dist,footprint,light,vis,c);\n    if facade.done {return facade.color;}\n    c=facade.color.rgb;\n",
        &land[to..],
        "\n}\n",
    ]
    .concat()
    .replacen("fn landscape(", "fn facade_landscape(", 1);
    let entry = "@fragment fn facade_fs(s:Surface)->@location(0) vec4f{\n    var f=s;f.part=3.5;return landscape(f);";
    assert_eq!(out.matches(entry).count(), 1, "facade entry");
    out = out.replacen(entry, &entry.replace("return landscape(", "return facade_landscape("), 1);
    out.push_str("\nstruct FacadeOut{color:vec4f,done:bool}\nfn facade_forward(s:Surface,p:vec3f,n:vec3f,dist:f32,footprint:f32,light:f32,vis:f32,albedo:vec3f)->FacadeOut{\n    var c=albedo;\n");
    out.push_str(&body);
    out.push_str("    return FacadeOut(vec4f(c,0.),false);\n}\n");
    out.push_str(&common);
    out
}
/// Daylight text for arm K/KR/KM/KFM/KFRM (leaf_shared.rs): grove_vs and leaf_vs thin plants
/// below 4 m using one identical conservative test from the shared hub + margin in g.leaf_center.w.
/// Plants >= 4 m, all other passes, daylight.metal (arm A), and daylight_f.metal (arm F) are untouched.
fn shared_low(source: &str) -> String {
    let mut out = source.to_string();
    for (old, new) in [
        (
            "@vertex fn grove_vs(",
            "fn low_gone(p:vec3f,h:f32,variant:f32,hub:vec3f)->bool{\n return h<4. && distance(p,hub)>grove_reach(h,variant)+g.leaf_center.w;\n}\n@vertex fn grove_vs(",
        ),
        (
            "    if d2>reach*reach || (close &&",
            "    if (h>=4. && d2>reach*reach) || low_gone(v.p,h,v.c.z,g.leaf_center.xyz) || (close &&",
        ),
        (
            "if v.n.x<4. && distance(v.p,hub)>grove_reach(v.n.x,v.c.z) {",
            "if low_gone(v.p,v.n.x,v.c.z,hub) {",
        ),
    ] {
        assert_eq!(out.matches(old).count(), 1, "shared_low anchor: {old}");
        out = out.replacen(old, new, 1);
    }
    out
}
/// The constants `generate` freezes for a clear dusk, applied to a candidate.
fn clear_dusk240(day: &str) -> String {
    let mut clear = day.to_string();
    for (field, value) in [("g.sun.w", "0.24f"), ("g.climate.x", "0.0f"), ("g.atmosphere.x", "0.0f")] {
        let ident = |b: u8| b.is_ascii_alphanumeric() || b == b'_';
        let s = clear.as_bytes();
        for (i, _) in clear.match_indices(field) {
            assert!(i == 0 || (!ident(s[i - 1]) && s[i - 1] != b'.'));
            assert!(!s.get(i + field.len()).is_some_and(|&b| ident(b)));
        }
        clear = clear.replace(field, value);
    }
    clear
}
/// 246: helper-thread early miss on the four safe fragment hardware queries only
/// (`nativeAny`, `reflectedHit`, `reliefHit`, `airHit`). Leaves `nativeHit` untouched
/// because Naga emits `material(h.y)` before `h.y >= 0.0` in `reefHit`.
fn helper246(msl: &str) -> String {
    const HEAD: &str = "    using namespace metal::raytracing;\n";
    const MISS: &str = "    if (hit.type == intersection_type::none) ";
    assert!(!msl.contains("simd_is_helper_thread"), "helper246: already instrumented");
    let parts = msl.split(HEAD).collect::<Vec<_>>();
    assert_eq!(parts.len(), 6, "helper246: expected 5 hardware queries");
    let mut out = String::with_capacity(msl.len() + 256);
    out.push_str(parts[0]);
    let mut seen = Vec::with_capacity(5);
    let mut patched = 0usize;
    for (i, body) in parts[1..].iter().enumerate() {
        let prefix = parts[i];
        let brace = prefix.rfind('{').expect("helper246: missing function brace");
        let sig = &prefix[..brace];
        let close = sig.rfind(')').expect("helper246: missing signature close");
        let open = sig[..close].rfind('(').expect("helper246: missing signature open");
        let name = sig[..open]
            .split_whitespace()
            .last()
            .expect("helper246: missing query name");
        let args = sig[open + 1..close]
            .split(',')
            .map(|a| a.split_whitespace().last().expect("helper246: missing arg"))
            .collect::<Vec<_>>();
        assert_eq!(args.len(), 5, "helper246: {name} arity");
        seen.push(name);
        let end = body.find("\n}\n").expect("helper246: end of query");
        let query = &body[..end];
        let miss_at = query
            .find(MISS)
            .unwrap_or_else(|| panic!("helper246: missing miss return in {name}"));
        let miss_tail = &query[miss_at + MISS.len()..];
        let miss = &miss_tail[..miss_tail.find('\n').expect("helper246: miss newline")];
        let want_miss = format!("return metal::float2({}, -1.0f);", args[2]);
        assert_eq!(miss, want_miss, "helper246: unexpected miss return in {name}: {miss}");
        match name {
            "nativeAny" | "reflectedHit" | "reliefHit" | "airHit" => {
                out.push_str(&format!("    if (metal::simd_is_helper_thread()) {miss}\n"));
                patched += 1;
            }
            "nativeHit" => {}
            other => panic!("helper246: unexpected hardware query {other}"),
        }
        out.push_str(HEAD);
        out.push_str(body);
    }
    seen.sort_unstable();
    assert_eq!(
        seen,
        ["airHit", "nativeAny", "nativeHit", "reflectedHit", "reliefHit"],
        "helper246: hardware query set drifted"
    );
    assert_eq!(patched, 4, "helper246: patched count");
    assert_eq!(out.matches("simd_is_helper_thread()").count(), 4);
    out
}
// Build 189 D and Build 191 N both specialize the two predicates in MSL.
// The sun direction, sky, lamps, RT and material inputs remain frame data.
// Keep every entry point, argument, hardware intersection and sampling site.
// An emitter change that affects the function boundary must fail the build.
fn period_library(mut msl: String, night: bool) -> String {
    // use_daylight checks positive gain for both the view and its mirror.
    // Keep twilight, night and the generic fallback on their original path.
    if !night {
        let marker = "\nbool no_direct_sun(\n";
        assert_eq!(msl.matches(marker).count(), 1);
        let i = msl.find(marker).unwrap();
        let start = i + msl[i..].find(") {\n").unwrap() + 4;
        let end = start + msl[start..].find("\n}\n").unwrap();
        assert_eq!(&msl[start..end], "    float _e3 = g.sun.w;\n    return _e3 <= 0.0;");
        msl.replace_range(start..end, "    return false;");
    }
    for name in ["at_night", "period_has"] {
        let marker = format!("\nbool {name}(\n");
        assert_eq!(msl.matches(&marker).count(), 1, "expected unique {name}");
        let i = msl.find(&marker).unwrap();
        let start = i + msl[i..].find(") {\n").unwrap() + 4;
        let end = start + msl[start..].find("\n}\n").unwrap();
        let body = &msl[start..end];
        assert!(body.contains("return ") && !body.contains('{') && !body.contains('}'));
        assert!(body.contains(if name == "at_night" { "g.sun.w" } else { "g.canopy_origin.w" }));
        let on = night && name == "at_night";
        msl.replace_range(start..end, if on { "    return true;" } else { "    return false;" });
    }
    msl
}

pub(super) fn generate() {
    println!("cargo:rerun-if-changed=src/apple/lighting.wgsl");
    println!("cargo:rerun-if-changed=src/apple/condensation.wgsl");
    println!("cargo:rerun-if-changed=src/apple/intersection.metal");
    println!("cargo:rerun-if-changed=src/apple/reflected_hit.metal");
    let dir = PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    for (name, rt) in [("apple", false), ("hardware", true)] {
        let source = scene(rt);
        let library = compile(&source, rt);
        fs::write(dir.join(format!("{name}.metal")), &library).unwrap();
        if rt {
            let day = period_library(library.clone(), false);
            // Freeze only uniform reads covered by use_daylight + use_clear_dusk.
            // Do not fold cloud movement, eclipse, sun direction or visibility of surfaces.
            let mut clear = day.clone();
            for (field, value, count) in [
                ("g.sun.w", "0.24f", 33),
                ("g.climate.x", "0.0f", 40),
                ("g.atmosphere.x", "0.0f", 7),
            ] {
                assert_eq!(clear.matches(field).count(), count, "review clear dusk: {field}");
                let ident = |b: u8| b.is_ascii_alphanumeric() || b == b'_';
                for (i, _) in clear.match_indices(field) {
                    let s = clear.as_bytes();
                    assert!(i == 0 || (!ident(s[i - 1]) && s[i - 1] != b'.'));
                    assert!(!s.get(i + field.len()).is_some_and(|&b| ident(b)));
                }
                clear = clear.replace(field, value);
            }
            fs::write(dir.join("clear_dusk.metal"), clear).unwrap();
            fs::write(dir.join("daylight.metal"), day).unwrap();
            fs::write(dir.join("nocturnal.metal"), period_library(library, true)).unwrap();
            let low = period_library(compile(&shared_low(&source), true), false);
            fs::write(dir.join("daylight_shared.metal"), low).unwrap();
            // The first line tells pick240.rs which text it has compiled.
            for (tag, split, bound) in [("f", true, false), ("d", false, true), ("fd", true, true)] {
                let day = period_library(compile(&source240(&source, split, bound), true), false);
                let label = format!("// pick240 {}\n", tag.to_uppercase());
                fs::write(dir.join(format!("daylight_{tag}.metal")), format!("{label}{day}")).unwrap();
                let clear = clear_dusk240(&day);
                fs::write(dir.join(format!("clear_dusk_{tag}.metal")), format!("{label}{clear}")).unwrap();
            }
            // 246: H (4-query helper skip on A) and HF (4-query helper skip on F).
            // Keep A, F, D, FD texts untouched; inspectable MSL emitted for both periods.
            let day_a = fs::read_to_string(dir.join("daylight.metal")).unwrap();
            let day_f_full = fs::read_to_string(dir.join("daylight_f.metal")).unwrap();
            let day_f = day_f_full
                .strip_prefix("// pick240 F\n")
                .expect("helper246: missing F header");
            for (tag, base) in [("h", day_a.as_str()), ("hf", day_f)] {
                let day_h = helper246(base);
                let label = format!("// pick240 {}\n", tag.to_uppercase());
                fs::write(dir.join(format!("daylight_{tag}.metal")), format!("{label}{day_h}")).unwrap();
                let clear_h = clear_dusk240(&day_h);
                fs::write(dir.join(format!("clear_dusk_{tag}.metal")), format!("{label}{clear_h}")).unwrap();
            }
            // 246g: G (terrain04 candidate) and GF (terrain04 + F facade split).
            // Official shaders/scene.wgsl and all existing libraries stay untouched.
            println!("cargo:rerun-if-changed=src/apple/terrain246.wgsl");
            let source_g = scene_with(true, Some(include_str!("src/apple/terrain246.wgsl")));
            for (tag, split) in [("g", false), ("gf", true)] {
                let wgsl = if split { source240(&source_g, true, false) } else { source_g.clone() };
                let day_g = period_library(compile(&wgsl, true), false);
                let label = format!("// pick240 {}\n", tag.to_uppercase());
                fs::write(dir.join(format!("daylight_{tag}.metal")), format!("{label}{day_g}")).unwrap();
                let clear_g = clear_dusk240(&day_g);
                fs::write(dir.join(format!("clear_dusk_{tag}.metal")), format!("{label}{clear_g}")).unwrap();
            }
            // Build from the same hardware source. The runtime guard mirrors this
            // exact predicate, so a change to the WGSL must be reviewed here.
            let predicate = "fn at_night()->bool {return g.sun.w==0.&&!sunset();}";
            assert_eq!(
                source.matches(predicate).count(),
                1,
                "night predicate changed"
            );
            let night = source.replace(predicate, "fn at_night()->bool {return true;}");
            fs::write(dir.join("night.metal"), compile(&night, true)).unwrap();
        }
    }
    fs::write(dir.join("post.metal"), compile(&shader("post"), false)).unwrap();
}
