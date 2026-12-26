//! May this switch of C6 work on a page, and who else asked for it? One
//! answer for both routes, and never a silent one: if C6 stands back, the log
//! says for whom, if the other one does, it says that too.
use super::here;
use crate::world::Mesh;

pub(super) fn wanted(name: &str) -> Option<String> {
    if !cfg!(all(target_os = "macos", feature = "dev", not(any(feature = "apple-native", feature = "survey143")))) {
        return None;
    }
    if here::OLD { super::order::asked_among_old(name) } else { super::order::asked(name) }
}
use super::order::asked as active;
const GPU: &[u8] = include_bytes!("../gpu.rs");
/// SKY261_C, if C1 is in this tree and shares the vertices of this page.
pub(super) fn c1() -> Option<String> {
    const HOOK: bool = has(GPU, b"city261::facade(");
    active("SKY261_C").filter(|v| match v.as_str() {
        "d04" | "near" | "plane" | "plane_strict" | "compact" | "compact_strict" => HOOK,
        // Happens while the city is read, long before us.
        "decode" => !here::YIELD.contains(&"SKY261_C=decode"),
        _ => false,
    })
}
/// B cuts pages 1 to 22 into clusters, unless it is held to page 00. With blanks
/// around its name B refuses to start.
fn b() -> Option<String> {
    let only = std::env::var("SKY261_B_BASE").as_deref() == Ok("only") && std::env::var("SKY261_B_BATCH").map_or(true, |v| matches!(v.as_str(), "" | "0" | "1"));
    active("SKY261_B").filter(|v| v.trim() == v && !only)
}
/// Is `line` anywhere in `text`? For what gpu.rs looks like when it is compiled.
pub(super) const fn has(text: &[u8], line: &[u8]) -> bool {
    let mut i = 0;
    while i + line.len() <= text.len() {
        if text[i] == line[0] {
            let mut k = 1;
            while k < line.len() && text[i + k] == line[k] {
                k += 1;
            }
            if k == line.len() {
                return true;
            }
        }
        i += 1;
    }
    false
}
const DAILY: bool = has(GPU, b"matches!(twilight_policy,TwilightPolicy::DevFlight(_))");
const C4_HOOK: bool = has(GPU, b"c4261::page(");

/// Err: this page is not ours, and why. Ok: who was asked for as well and
/// stands back for us. `moves`: triangles change places or vertices numbers
/// that somebody could have kept. `me`: the switch.
pub(super) fn open(me: &str, moves: bool) -> Result<Vec<String>, String> {
    let mut back = vec![];
    // B1/r5 and r7 have their clusters built in, no switch tells of them. B1 puts its own
    // buffers in the place of ours after us.
    if DAILY {
        return Err("the clusters of B1 are built into this tree (daily)".into());
    }
    // C4 has worked on the vertices before us if it runs at all. It is asked
    // itself: C4/r3 stands back for C6, C4/r2 does not.
    if let Some(v) = active("SKY261_C4") {
        match here::C4 {
            Some(mode) => match mode() {
                Some(on) => return Err(format!("SKY261_C4 is on ({on}) and this C4 does not stand back, it has the page")),
                None => back.push(format!("SKY261_C4={v}")),
            },
            None if C4_HOOK => return Err(format!("SKY261_C4={v}, and this C4 has no answer for us: it is a first round, or it was installed after C6. Then run apply.py of C6 again")),
            None => {}
        }
    }
    // A6 draws page 00 a second time and adds to the shader that C6_KEY takes
    // its own from. It stands back for C6 without `+join`; with it both would
    // work, and nobody has looked at that yet. So we do not.
    if let Some(why) = super::order::rival(me) {
        return Err(why);
    }
    // It works only on what C4 has made. Without C4 it does nothing.
    if let Some(v) = active("SKY261_C4_IO") {
        back.push(format!("SKY261_C4_IO={v}"));
    }
    // Each of these draws the same pages with indices, vertices or shaders of
    // its own. Not so SKY261_HOUSE and _WINDOW: they work on page 00.
    // `here::YIELD` names those that stand back in this tree.
    let c6 = ["SKY261_C6_PAGE", "SKY261_C6_KEY"].into_iter().find(|n| *n != me);
    for name in ["SKY261_A", "SKY261_A1", "SKY261_A2", "SKY261_A5", "SKY261_A6", "SKY261_C5"].into_iter().chain(c6) {
        if let Some(v) = active(name) {
            if !here::YIELD.contains(&name) {
                return Err(format!("not together with {name}={v}"));
            }
            back.push(format!("{name}={v}"));
        }
    }
    if let Some(v) = b() {
        return Err(format!("not together with SKY261_B={v}, except with SKY261_B_BASE=only"));
    }
    // D2 writes down where single triangles stand before the page comes here.
    // Sharing keeps their places, another order does not, and an older D2 may
    // have kept numbers that `-pack` changes. D2_PACK adds indices of its own.
    if let Some(v) = active("SKY261_D2") {
        if here::YIELD.contains(&"SKY261_D2") {
            back.push(format!("SKY261_D2={v}"));
        } else if moves || active("SKY261_D2_PACK").is_some() {
            return Err(format!("SKY261_D2={v} keeps places and numbers of its own, use a mode without order and pack, and no SKY261_D2_PACK"));
        }
    }
    Ok(back)
}
/// The tiles are every range that is ever drawn on its own. Not so for a mesh
/// with a cut, glass, other tiles or casters that are not the whole of it.
pub(super) fn plain(m: &Mesh) -> Result<(), String> {
    if m.cut != 0 || m.glass_start != 0 || !m.tiles.is_empty() || !(m.casters.is_empty() || m.casters == (0..m.indices.len() as u32)) {
        return Err("no plain district page".into());
    }
    Ok(())
}
pub(super) use super::order::say;
