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
// Reuse the actual A3T owner test, mask addressing and clip modification.
// The extra entry converts that test's result to the same flat interface.
// All other A3T entry points and their varyings stay as authored.
const OWNER: &str = "@vertex fn a3t_owner_vs(a:Facade,@builtin(vertex_index) i:u32)->Surface{";
const HELPER: &str = "fn k14_owner(a:Facade,i:u32)->Surface{";
const ENTRY: &str = "
@vertex fn a3t_owner_vs(a:Facade,@builtin(vertex_index) i:u32)->K14Out{
 return k14_pack(k14_owner(a,i));
}
";

pub(in crate::gpu) fn source<'a>(scene: Cow<'a,str>, enabled: bool, night: bool) -> Cow<'a,str> {
    if !enabled {
        return scene;
    }
    let mut out = scene.into_owned();
    let owner = out.find(OWNER);
    if let Some(at) = owner {
        out.replace_range(at..at + OWNER.len(), HELPER);
    }
    out.push_str(COMMON);
    if owner.is_some() {
        out.push_str(ENTRY);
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
    mode: Mode, _id: usize, data: &mut Data, original: Option<&mut [u32]>,
) -> Result<(), &'static str> {
    let original = original.ok_or("K14 requires a shared original stream")?;
    let tracing = trace();
    let n = data.vertices.len() / 24;
    let clock = tracing.then(std::time::Instant::now);
    let _totals = k14_algorithm::rewrite(
        &mut data.vertices, &mut data.indices, original,
        data.clusters.iter().map(|c| (c.first, c.count)), mode,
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
