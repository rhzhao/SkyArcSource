// Offline C03 model only. This module cannot be built into the application.
#[cfg(not(test))]
compile_error!("No live JF1-01 pipeline in R4");
use super::lab218 as lab;
use lab::{Lib, Pick};
use super::jf1_caps::Publication;

#[derive(Clone,Copy)]
struct Pair {
    lib: Lib,
    origin: &'static str,
    full: &'static str,
    full_sha: &'static str,
    companion: &'static str,
    companion_sha: &'static str,
}

fn lib_id(lib: Lib) -> u8 {
    match lib {
        Lib::Raster => 0,
        Lib::Hardware => 1,
        Lib::Daylight => 2,
        Lib::ClearDusk => 3,
        Lib::Nocturnal => 4,
        Lib::Night => 5,
    }
}

#[derive(Clone,Copy)]
struct Request {
    // Measured by pointer identity after the final period selection.
    selected: u8,
    quality: u8,
    main_day_or_dusk: bool,
    proof: Option<Publication>,
}

impl Request {
    fn allows(&self, lib: Lib) -> bool {
        self.selected == lib_id(lib)
            && self.main_day_or_dusk
            && matches!((self.quality, lib),
                    (1, Lib::Daylight | Lib::ClearDusk)
                    | (2, Lib::Hardware | Lib::Daylight | Lib::ClearDusk))
            && self.proof.is_some_and(|x| x.ready())
    }
}

// PAIRS and A_INPUT are frozen by the fixture generator after hashing actual
// text. The full library is provenance only. A stays the ordinary program.
// No runtime directory fallback and no matching by name or addresses alone.
fn matching(lib: Lib, p: Pick, r: &Request) -> Option<&'static Pair> {
    if !r.allows(lib) || !p.note.is_empty() || p.origin != lab::arm().library_dir()? {
        return None;
    }
    let marker = match p.origin {
        "FS" => "// duo219 JF1-01 split",
        "F" => "// duo219 JF1-01 on",
        _ => return None,
    };
    let mut rows = PAIRS.iter().filter(|row| row.lib == lib && row.origin == p.origin);
    let row = rows.next()?;
    (rows.next().is_none() && row.full_sha == p.sha && row.full == p.src
        && row.full_sha != A_INPUT[lib_id(lib) as usize].1
        && row.full.lines().nth(2) == Some(marker)
        && row.companion.lines().nth(2) == Some(marker)
        && row.companion_sha != row.full_sha
        && row.companion_sha.len() == 64).then_some(row)
}

fn checked_pick(lib: Lib, a: &'static str, request: &Request) -> Result<Pick, String> {
    let id = lib_id(lib);
    let (src, sha) = A_INPUT[id as usize];
    if src != a {
        return Err("wrong baseline; discard this sample".into());
    }
    let raw = lab::pick(lib, a);
    if raw.origin == "A" {
        if raw.src == a && raw.sha == sha && matches!(raw.note, "" | "missing" | "compile") {
            return Ok(raw);
        }
        return Err("untrusted baseline receipt".into());
    }
    if matching(lib, raw, request).is_some() {
        return Ok(raw);
    }
    if !lab::lib_sha(id).is_empty() {
        // An incompatible full variant won the race. Never compile it or
        // claim that A matched it. Quarantine the sample; fresh A required.
        return Err("incompatible frozen owner; restart A".into());
    }
    Ok(Pick { src:a, origin:"A", sha, note:"missing" })
}
