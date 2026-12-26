// Conversion belongs to one unpublished scene. No static mutable state or
// second loader. See k14_algorithm for the corner contract.
use super::{Data, k14_algorithm};
pub(in crate::gpu) use super::k14_algorithm::Mode;
use std::borrow::Cow;

pub(in crate::gpu) const ENTRIES: [&str; 2] = ["k14_fs", "k14_mirror_fs"];
const COMMON: &str = include_str!("key14.wgsl");
const DAY: &str = "
fn k14_shade(s:K14Out)->vec4f{
 var f=k14_surface(s); f.part=3.5; return tagged(f,s.part);
}
";
const NIGHT: &str = "
fn k14_shade(s:K14Out)->vec4f{return landscape(k14_surface(s));}
";
const FRAGMENTS: &str = "
@fragment fn k14_fs(s:K14Out)->@location(0) vec4f{return k14_shade(s);}
@fragment fn k14_mirror_fs(s:K14Out)->@location(0) vec4f{
 if s.p.y+g.origin.y<0. {discard;}
 return k14_shade(s);
}
";
// Solid has already rewritten both the owner signature and its final return
// before this hook. Keep the exact mask and place path. Invariance belongs
// to the vertex position output, never to the fragment input.
const OWNER_PREFIX: &str = "@vertex fn a3t_owner_vs(";
const OWNER: &str = "@vertex fn a3t_owner_vs(a:Facade,@builtin(vertex_index) i:u32)->A3tStable{";
const HELPER: &str = "fn k14_owner(a:Facade,i:u32)->A3tStable{";
const OUTPUT: &str = "@vertex fn a3t_owner_vs(a:Facade,@builtin(vertex_index) i:u32)->K14Owner{";
const ENTRY: &str = "
struct K14Owner {
 @invariant @builtin(position) clip:vec4f,
 @location(0) p:vec3f,
 @location(1) @interpolate(flat) n:vec3f,
 @location(2) @interpolate(flat) paint:vec4f,
 @location(3) local:vec3f,
 @location(4) @interpolate(flat) part:f32,
 @location(5) road:vec2f,
}
@vertex fn a3t_owner_vs(a:Facade,@builtin(vertex_index) i:u32)->K14Owner{
 let s=k14_owner(a,i);
 return K14Owner(s.clip,s.p,s.n,s.paint,s.local,s.part,s.paint.xy);
}
";

pub(in crate::gpu) fn owner(scene: &str, enabled: bool) -> bool {
    scene.matches(OWNER_PREFIX).count() == 1
        && scene.matches(if enabled { OUTPUT } else { OWNER }).count() == 1
        && (!enabled || (scene.matches(HELPER).count() == 1 && scene.contains(ENTRY)))
}

pub(in crate::gpu) fn source<'a>(
    scene: Cow<'a,str>, enabled: bool, night: bool, overlay: bool,
) -> Cow<'a,str> {
    if !enabled {
        return scene;
    }
    let mut out = scene.into_owned();
    assert_eq!(out.matches(OWNER_PREFIX).count(), usize::from(overlay), "K14 unexpected A3T generation");
    if overlay {
        assert!(owner(&out, false), "K14 requires the generated Solid owner");
        let at = out.find(OWNER).expect("K14 generated owner");
        out.replace_range(at..at + OWNER.len(), HELPER);
    }
    out.push_str(COMMON);
    if overlay {
        out.push_str(ENTRY);
        assert!(owner(&out, true), "K14 unmatched Solid owner");
    }
    if night {
        out.push_str(NIGHT);
        out.push_str(FRAGMENTS);
    }
    Cow::Owned(out)
}
pub(in crate::gpu) fn pages(mut source: String, enabled: bool) -> String {
    if enabled {
        source.push_str(DAY);
        source.push_str(FRAGMENTS);
    }
    source
}

pub(super) fn choose() -> Option<Mode> {
    if !cfg!(all(target_os="macos",feature="dev",not(any(feature="apple-native",feature="survey143")))) {
        return None;
    }
    #[cfg(all(test, target_os="macos", feature="dev", not(any(feature="apple-native",feature="survey143"))))]
    {
        let active = |x: &str| !matches!(x.trim().to_ascii_lowercase().as_str(),""|"off"|"0"|"none"|"false"|"base");
        let token = std::env::var("SKY261_C1_R14").ok()?;
        if !active(&token) {
            return None;
        }
        let other = ["C","C_SURVEY","C1_IO","C2","C4","C4_IO","C5","C6","C6_KEY","C6_PAGE",
            "C6_LOD","C6_B6","B","B_BASE","B6"].into_iter().any(|name| {
            std::env::var(format!("SKY261_{name}")).is_ok_and(|s|active(&s))
        });
        let selected = match token.as_str() {
            "same" => Some(Mode::Same),
            "first" => Some(Mode::First),
            "guard" => Some(Mode::Guard),
            "pack" => Some(Mode::Pack),
            _ => None,
        };
        if other || selected.is_none() {
            eprintln!("[K14] rejected configuration");
            return None;
        }
        selected
    }
    #[cfg(not(all(test, target_os="macos", feature="dev", not(any(feature="apple-native",feature="survey143")))))]
    { None }
}

pub(super) fn transform(
    mode: Mode, _id: usize, data: &mut Data, original: Option<&mut [u32]>, shared_rows: usize,
) -> Result<(), &'static str> {
    let original = original.ok_or("K14 requires a shared original stream")?;
    let tracing = trace();
    let n = data.vertices.len() / 24;
    let clock = tracing.then(std::time::Instant::now);
    let _totals = k14_algorithm::rewrite(
        &mut data.vertices, &mut data.indices, original,
        data.clusters.iter().map(|c| (c.first, c.count)), mode, shared_rows,
    )?;
    if let Some(t) = clock {
        eprintln!("[K14] page={} mode={mode:?} vertices={} kept={} dag={} original={} clusters={} changed={:?} road={:?} glass={:?} micros={}",
            _id, n, data.vertices.len()/24, data.indices.len(), original.len(), data.clusters.len(),
            _totals.redirected, _totals.roads, _totals.glass, t.elapsed().as_micros());
    }
    Ok(())
}

pub(in crate::gpu) fn trace() -> bool {
    cfg!(all(test, target_os="macos", feature="dev"))
        && std::env::var("SKY261_C1_R14_TRACE").as_deref() == Ok("1")
}
// This is a corner stream, not the archive's vertex-to-vertex map. The
// selected representative may differ across two uses of the same source ID.
// Do not publish a partially checked page or retain its E2 bindings.
pub(super) fn verify_shared_indices(
    mesh: &crate::world::Mesh, remap: Option<&[u32]>, bytes: &[u8], stride: u64,
) -> Result<(), &'static str> {
    let ids = remap.ok_or("K14 missing final original indices")?;
    if stride != 24 || bytes.is_empty() || bytes.len() % 24 != 0
        || ids.is_empty() || ids.len() != mesh.indices.len() || ids.len() % 3 != 0
    {
        return Err("K14 shared corner extent");
    }
    let vertices = bytes.len() / 24;
    for (&source, &id) in mesh.indices.iter().zip(ids) {
        let xyz = &mesh.vertices.get(source as usize).ok_or("K14 invalid source corner")?.p;
        if id as usize >= vertices || !xyz.iter().all(|x| x.is_finite()) {
            return Err("K14 invalid shared corner");
        }
        let at = id as usize * 24;
        if &bytes[at..at+12] != bytemuck::bytes_of(xyz) {
            return Err("K14 shared geometry changed");
        }
    }
    Ok(())
}
fn code(source: &str) -> Option<String> {
    let mut raw = String::with_capacity(source.len());
    let mut chars = source.chars().peekable();
    let mut depth = 0usize;
    while let Some(c) = chars.next() {
        match (c, chars.peek().copied()) {
            ('/', Some('/')) if depth == 0 => {
                chars.next();
                chars.find(|c| matches!(c, '\u{a}'..='\u{d}' | '\u{85}' | '\u{2028}' | '\u{2029}'));
                raw.push(' ');
            }
            ('/', Some('*')) => {
                chars.next();
                depth += 1;
                raw.push(' ');
            }
            ('*', Some('/')) if depth != 0 => {
                chars.next();
                depth -= 1;
            }
            _ if depth == 0 => raw.push(c),
            _ => {}
        }
    }
    if depth != 0 {
        return None;
    }
    Some(raw.split_ascii_whitespace().collect::<Vec<_>>().join(" "))
}


// Independent approved declarations, never taken from the generated scene.
const FACT_VS: &str = r#"struct K14Out {
 @builtin(position) clip:vec4f,
 @location(0) p:vec3f,
 @location(1) @interpolate(flat) n:vec3f,
 @location(2) @interpolate(flat) paint:vec4f,
 @location(3) local:vec3f,
 @location(4) @interpolate(flat) part:f32,
 @location(5) road:vec2f,
}
fn k14_pack(s:Surface)->K14Out{
 return K14Out(s.clip,s.p,s.n,s.paint,s.local,s.part,s.paint.xy);
}
@vertex fn k14_vs(a:Facade)->K14Out{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 return k14_pack(place(unpack_survey(packed)));
}
fn k14_surface(s:K14Out)->Surface{
 let along=s.paint.w>=24. && s.paint.w<=27.;
 return Surface(s.clip,s.p,s.n,vec4f(select(s.paint.xy,s.road,along),s.paint.zw),s.local,s.part,vec2f(s.part-3.5));
}
"#;
const FACT_DAY: &str = r#"
fn k14_shade(s:K14Out)->vec4f{
 var f=k14_surface(s); f.part=3.5; return tagged(f,s.part);
}
"#;
const FACT_NIGHT: &str = r#"
fn k14_shade(s:K14Out)->vec4f{return landscape(k14_surface(s));}
"#;
const FACT_FRAGMENTS: &str = r#"
@fragment fn k14_fs(s:K14Out)->@location(0) vec4f{return k14_shade(s);}
@fragment fn k14_mirror_fs(s:K14Out)->@location(0) vec4f{
 if s.p.y+g.origin.y<0. {discard;}
 return k14_shade(s);
}
"#;

// Guard keeps both the classic facade shader and the original fallback path.
const FACT_PLAIN: &str = r#"
@vertex fn facade_vs(a:Facade)->Surface{
 let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
 return place(unpack_survey(packed));
}
@fragment fn mirror_land_fs(s:Surface)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. || (g.optics.x>.5 && s.part>=91.) {discard;}
    return landscape(s);
}
@fragment fn land_fs(s:Surface)->@location(0) vec4f{return landscape(s);}
"#;
const FACT_PAGES: &str = r#"
@fragment fn page_fs(s:Surface)->@location(0) vec4f{var f=s;f.part=3.5;return tagged(f,s.part);}
@fragment fn mirror_page_fs(s:Surface)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. {discard;}
    var f=s;f.part=3.5;return tagged(f,s.part);
}
"#;

fn declarations(s: &str) -> Option<Vec<&str>> {
    let mut items = Vec::new();
    let (mut at, mut depth) = (0, 0usize);
    for (i, c) in s.bytes().enumerate() {
        match c {
            b'{' => depth += 1,
            b'}' => depth = depth.checked_sub(1)?,
            b';' => {}
            _ => continue,
        }
        if depth == 0 {
            items.push(s[at..=i].trim());
            at = i + 1;
        }
    }
    (depth == 0 && s[at..].trim().is_empty()).then_some(items)
}

// None = vertex module in day or dusk. Some(false) = City pages.
// Some(true) = complete sunset or night module. Actual entry names, full
// active declarations and clip expressions must match before shader creation.
pub(in crate::gpu) fn mirror_contract(shader: &str, fragments: Option<bool>) -> bool {
    let Some(active) = code(shader) else { return false };
    let Some(items) = declarations(&active) else { return false };
    let expected = |fact: &str| {
        let Some(text) = code(fact) else { return false };
        declarations(&text).is_some_and(|want| {
            !want.is_empty() && want.iter().all(|item| items.iter().filter(|x| *x == item).count() == 1)
        })
    };
    expected(FACT_VS) && expected(FACT_PLAIN)
        && ["struct K14Out", "fn k14_pack(", "fn k14_vs(", "fn k14_surface(",
            "fn facade_vs(", "fn land_fs(", "fn mirror_land_fs("]
            .into_iter().all(|s| active.matches(s).count() == 1)
        && ["fn k14_shade(", "fn k14_fs(", "fn k14_mirror_fs("]
            .into_iter().all(|s| active.matches(s).count() == usize::from(fragments.is_some()))
        && fragments.is_none_or(|night| {
            (if night { expected(FACT_NIGHT) } else { expected(FACT_DAY) && expected(FACT_PAGES) })
                && expected(FACT_FRAGMENTS)
        })
}
