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
// B6/r17. Private rows carry a window record instead of a normal.
const ENTRY_GLOW: &str = "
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
 var s=k14_owner(a,i);
 if a.normal_material.y==-128 {s.n=vec3f(.6,-.8,0.);s.paint=b6_paint(a,s.paint);}
 return K14Owner(s.clip,s.p,s.n,s.paint,s.local,s.part,s.paint.xy);
}
";
fn entry(scene: &str) -> &'static str {
    if scene.contains(super::glow::NEEDLE) { ENTRY_GLOW } else { ENTRY }
}

pub(in crate::gpu) fn owner(scene: &str, enabled: bool) -> bool {
    scene.matches(OWNER_PREFIX).count() == 1
        && scene.matches(if enabled { OUTPUT } else { OWNER }).count() == 1
        && (!enabled || (scene.matches(HELPER).count() == 1 && scene.contains(entry(scene))))
}

// The source of truth for a Solid owner is independent of the live A3T module.
// Normalize comments and whitespace, then compare the complete mask and owner.
const FACT_SOLID: &str = r#"
@group(2) @binding(1) var<storage, read> a3t_mask:array<u32>;
struct A3tStable{
 @invariant @builtin(position) clip:vec4f,@location(0) p:vec3f,@location(1) n:vec3f,
 @location(2) paint:vec4f,@location(3) local:vec3f,@location(4) @interpolate(flat) part:f32, @location(5) occlusion:vec2f
}
fn a3t_stable(s:Surface)->A3tStable{
    return A3tStable(s.clip,s.p,s.n,s.paint,s.local,s.part,s.occlusion);
}
@vertex fn a3t_owner_vs(a:Facade,@builtin(vertex_index) i:u32)->A3tStable{
    let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));
    var s=place(unpack_survey(packed));
    if a.normal_material.w==37 && a.u>.103 {
        let word=i>>5u;
        let first=a3t_mask[0];
        if word>=first && word-first<arrayLength(&a3t_mask)-1u {
            if (a3t_mask[1u+word-first] & (1u << (i&31u)))!=0u {
                s.clip=vec4f(0.,0.,-1.,1.);
            }
        }
    }
    return a3t_stable(s);
}
"#;

fn solid_contract(items: &[&str], converted: bool) -> bool {
    let Some(mut fact) = code(FACT_SOLID) else { return false; };
    if converted {
        fact = fact.replacen(OWNER, HELPER, 1);
    }
    let Some(want) = declarations(&fact) else { return false; };
    want.len() == 4 && want.iter().all(|d| items.iter().filter(|a| *a == d).count() == 1)
}

pub(in crate::gpu) struct SolidProof(bool);

#[inline(never)]
pub(in crate::gpu) fn candidate<'a>(
    scene: Cow<'a, str>, night: bool, overlay: bool,
) -> Option<(Cow<'a,str>, SolidProof)> {
    let mut out = scene.into_owned();
    if out.matches(OWNER_PREFIX).count() != usize::from(overlay) {
        return None;
    }
    if overlay {
        if !owner(&out, false) { return None; }
        let active = code(&out)?;
        let items = declarations(&active)?;
        if !solid_contract(&items, false) ||
            active.matches("fn a3t_owner_vs(").count() != 1 {
            return None;
        }
        let at = out.find(OWNER)?;
        out.replace_range(at..at + OWNER.len(), HELPER);
    }
    out.push_str(COMMON);
    if overlay { let entry = entry(&out); out.push_str(entry); }
    if night {
        out.push_str(NIGHT);
        out.push_str(FRAGMENTS);
    }
    Some((Cow::Owned(out), SolidProof(overlay)))
}

// Evaluate on the actual Arc daylight module after D1 preparation.
#[inline(never)]
pub(in crate::gpu) fn owner_after_d1(scene: &str, proof: &SolidProof) -> bool {
    let Some(active) = code(scene) else { return false; };
    let Some(items) = declarations(&active) else { return false; };
    let expected = usize::from(proof.0);
    if ["fn a3t_owner_vs(", "fn k14_owner(", "struct K14Owner",
        "struct A3tStable", "fn a3t_stable(", "a3t_mask:array<"]
        .into_iter().any(|s| active.matches(s).count() != expected) {
        return false;
    }
    if !proof.0 { return true; }
    let Some(entry) = code(entry(scene)) else { return false; };
    let Some(decls) = declarations(&entry) else { return false; };
    owner(scene, true) && solid_contract(&items, true) && decls.len() == 2 &&
        decls.iter().copied()
            .all(|item| items.iter().filter(|x| **x == item).count() == 1)
}

// The parent's specialized pages::source applies one unique replacement.
// Do not call that infallible parent API unless its prerequisite holds.
const PAGES_HEAD: &str = r#"fn landscape(s:Surface)->vec4f{
 let p=select(s.local,s.local+(g.eye.xyz+g.origin.xyz),s.part==3.5);
 var n=district_normal(s.n,s.local,s.part==3.5);"#;
pub(in crate::gpu) fn can_specialize(text: &str) -> bool {
    text.matches(PAGES_HEAD).count() == 1
}

#[inline(never)]
pub(in crate::gpu) fn baseline(text: &str, night: bool) -> bool {
    if !night && !can_specialize(text) { return false; }
    let Some(active) = code(text) else { return false; };
    let Some(items) = declarations(&active) else { return false; };
    let Some(normal) = code(FACT_PLAIN) else { return false; };
    let Some(expect) = declarations(&normal) else { return false; };
    expect.len() == 3 && expect.iter().all(|d| items.iter().filter(|a| *a == d).count() == 1)
        && ["a3t_owner_vs(", "fn k14_", "struct K14"].into_iter().all(|s| !active.contains(s))
}

#[inline(never)]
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
    Some(Mode::Pack)
}

pub(super) fn transform(
    mode: Mode, _id: usize, data: &mut Data, original: Option<&mut [u32]>, shared_rows: usize,
) -> Result<(), &'static str> {
    let original = original.ok_or("K14 requires a shared original stream")?;
    
    let _totals = k14_algorithm::rewrite(
        &mut data.vertices, &mut data.indices, original,
        data.clusters.iter().map(|c| (c.first, c.count)), mode, shared_rows,
    )?;
    
    Ok(())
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
        // B2 private glass normals reserve -128 in signed x or z.
        // Neither may be addressed by an original triangle, even at equal xyz.
        if bytes[at + 12] == 0x80 || bytes[at + 14] == 0x80 {
            return Err("K14 private normal in original stream");
        }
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
            ('*', Some('/')) if depth == 0 => return None,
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
#[inline(never)]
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
