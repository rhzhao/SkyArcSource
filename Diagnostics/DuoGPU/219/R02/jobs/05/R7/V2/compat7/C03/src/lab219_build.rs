//! C03 · Duo 219 shader-variant table, generated at build time after
//! `native_shaders::generate()`. Only files under `src/apple/bench219/<ARM>/`
//! that pass the static checks are copied into OUT_DIR and included. Hashes
//! are computed here so the running app never hashes a library.
//! `SKYARC_EXPERIMENT219=off` emits an empty table: every arm then runs A.
use std::fmt::Write as _;
use std::fs;
use std::path::Path;

pub const ARMS: [&str; 6] = ["G", "GS", "FS", "F", "F2", "GP"];
/// Library ids match lab218::Lib and 218 `Stats.library`.
pub const LIBS: [(&str, u8); 5] = [
    ("hardware", 1),
    ("daylight", 2),
    ("clear_dusk", 3),
    ("nocturnal", 4),
    ("night", 5),
];
/// Order of `A_SHA`: index = Lib id, post last.
pub const A_FILES: [&str; 7] = [
    "apple",
    "hardware",
    "daylight",
    "clear_dusk",
    "nocturnal",
    "night",
    "post",
];

pub fn generate() {
    println!("cargo:rerun-if-changed=lab219_build.rs");
    println!("cargo:rerun-if-env-changed=SKYARC_EXPERIMENT219");
    println!("cargo:rerun-if-changed=src/apple/bench219");
    // N01-R1-02: directory mtimes do not change on in-place edits, so list
    // every arm directory and every file explicitly.
    let dir = std::path::Path::new("src/apple/bench219");
    for arm in ARMS {
        let a = dir.join(arm);
        if a.is_dir() {
            println!("cargo:rerun-if-changed={}", a.display());
            if let Ok(rd) = fs::read_dir(&a) {
                for e in rd.flatten() {
                    println!("cargo:rerun-if-changed={}", e.path().display());
                }
            }
        }
    }
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    let root = std::path::PathBuf::from(std::env::var_os("CARGO_MANIFEST_DIR").unwrap());
    let off = matches!(
        std::env::var("SKYARC_EXPERIMENT219").as_deref(),
        Ok("off") | Ok("0") | Ok("OFF")
    );
    let native = cfg!(feature = "apple-native");
    println!("cargo:rerun-if-env-changed=SKYARC_ORDER_SCOPE");
    let strict = matches!(std::env::var("SKYARC_ORDER_SCOPE").as_deref(), Ok("strict"));
    let (table, manifest) = build_scoped(&root.join("src/apple/bench219"), &out, native, off, strict);
    fs::write(out.join("lab219_table.rs"), table).unwrap();
    fs::write(out.join("lab219_manifest.txt"), &manifest).unwrap();
    for line in manifest.lines().filter(|l| l.starts_with("reject")) {
        println!("cargo:warning=Duo219 {line}");
    }
}

/// Returns (Rust table, manifest text). Writes accepted copies to
/// `out/bench219/<ARM>/<lib>.metal`. Pure apart from those files.
pub fn build(dir: &Path, out: &Path, native: bool, off: bool) -> (String, String) {
    build_scoped(dir, out, native, off, false)
}

pub fn build_scoped(dir: &Path, out: &Path, native: bool, off: bool, strict: bool) -> (String, String) {
    let mut a_sha: Vec<String> = Vec::new();
    let mut a_src: Vec<Option<String>> = Vec::new();
    for f in A_FILES {
        let s = native
            .then(|| fs::read_to_string(out.join(format!("{f}.metal"))).ok())
            .flatten();
        a_sha.push(s.as_deref().map(|s| sha256_hex(s.as_bytes())).unwrap_or_default());
        a_src.push(s);
    }
    let state = if !native {
        "native-off"
    } else if off {
        "off"
    } else {
        "on"
    };
    let mut man = format!("state {state}\nscope {}\n", if strict { "strict" } else { "legacy" });
    for (f, h) in A_FILES.iter().zip(&a_sha) {
        let _ = writeln!(man, "A {f} {h}");
    }
    let mut rows = String::new();
    if native && !off && dir.is_dir() {
        // Unknown names are reported, never loaded.
        if let Ok(rd) = fs::read_dir(dir) {
            let mut names: Vec<_> = rd.flatten().map(|e| e.file_name()).collect();
            names.sort();
            for n in names {
                let n = n.to_string_lossy().into_owned();
                if !n.starts_with('.') && !n.ends_with(".md") && !ARMS.contains(&n.as_str()) {
                    let _ = writeln!(man, "reject {n} - unknown arm directory");
                }
            }
        }
        for arm in ARMS {
            let adir = dir.join(arm);
            if !adir.is_dir() {
                continue;
            }
            if let Ok(rd) = fs::read_dir(&adir) {
                let mut names: Vec<_> = rd.flatten().map(|e| e.file_name()).collect();
                names.sort();
                for n in names {
                    let n = n.to_string_lossy().into_owned();
                    let known = LIBS.iter().any(|(l, _)| format!("{l}.metal") == n);
                    if !n.starts_with('.') && !known {
                        let _ = writeln!(man, "reject {arm} {n} unknown file");
                    }
                }
            }
            for (lib, id) in LIBS {
                let p = adir.join(format!("{lib}.metal"));
                if !p.is_file() {
                    let _ = writeln!(man, "missing {arm} {lib}");
                    continue;
                }
                let Some(a) = a_src[id as usize].as_deref() else {
                    let _ = writeln!(man, "reject {arm} {lib} no A library");
                    continue;
                };
                let bytes = fs::read(&p).unwrap_or_default();
                match validate_scoped(&bytes, a, strict) {
                    Err(r) => {
                        let _ = writeln!(man, "reject {arm} {lib} {r}");
                    }
                    Ok(warn) => {
                        let o = out.join("bench219").join(arm);
                        fs::create_dir_all(&o).unwrap();
                        fs::write(o.join(format!("{lib}.metal")), &bytes).unwrap();
                        let h = sha256_hex(&bytes);
                        let same = if bytes == a.as_bytes() { " same-as-A" } else { "" };
                        let _ = writeln!(man, "accept {arm} {lib} {h}{same}{warn}");
                        let _ = writeln!(
                            rows,
                            "    (\"{arm}\", {id}, include_str!(concat!(env!(\"OUT_DIR\"), \"/bench219/{arm}/{lib}.metal\")), \"{h}\"),"
                        );
                    }
                }
            }
        }
    }
    let mut t = String::new();
    let _ = writeln!(t, "// Generated by graphics/lab219_build.rs. Do not edit.");
    let _ = writeln!(t, "pub(super) const STATE: &str = \"{state}\";");
    let _ = writeln!(t, "pub(super) const SCOPE: &str = \"{}\";", if strict { "strict" } else { "legacy" });
    let _ = writeln!(t, "pub(super) const MANIFEST: &str = \"{}\";", sha256_hex(man.as_bytes()));
    let _ = writeln!(t, "pub(super) const A_SHA: [&str; 7] = [");
    for h in &a_sha {
        let _ = writeln!(t, "    \"{h}\",");
    }
    let _ = writeln!(t, "];");
    let _ = writeln!(t, "/// (arm, lib id, source, sha256)");
    let _ = writeln!(t, "pub(super) static VARIANTS: &[(&str, u8, &str, &str)] = &[");
    t.push_str(&rows);
    let _ = writeln!(t, "];");
    (t, man)
}

/// Removes `//` and `/* */` comments (string literals kept), then joins
/// whitespace before `(` so `name (` and `name(` compare equal.
pub fn normalize(src: &str) -> String {
    let b = src.as_bytes();
    let mut o = String::with_capacity(src.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'"' {
            let s = i;
            i += 1;
            while i < b.len() && b[i] != b'"' {
                i += if b[i] == b'\\' { 2 } else { 1 };
            }
            i = (i + 1).min(b.len());
            o.push_str(&src[s..i]);
        } else if b[i..].starts_with(b"//") {
            while i < b.len() && b[i] != b'\n' {
                i += 1;
            }
        } else if b[i..].starts_with(b"/*") {
            i += 2;
            while i < b.len() && !b[i..].starts_with(b"*/") {
                i += 1;
            }
            i = (i + 2).min(b.len());
            o.push(' ');
        } else {
            let ch = src[i..].chars().next().unwrap();
            o.push(ch);
            i += ch.len_utf8();
        }
    }
    let mut n = String::with_capacity(o.len());
    let mut pending = String::new();
    for ch in o.chars() {
        if ch.is_whitespace() {
            pending.push(ch);
        } else {
            if ch != '(' {
                n.push_str(&pending);
            }
            pending.clear();
            n.push(ch);
        }
    }
    n.push_str(&pending);
    n
}

/// MSL entry points on normalized text: `[[attr]]* (vertex|fragment|kernel) T name(`,
/// allowing leading whitespace, attributes and signatures across lines.
pub fn entries(src: &str) -> Vec<String> {
    // N01-R2-07: preprocessor lines and [[...]] attributes (which may hold
    // parentheses) are not part of a declaration's token stream.
    let t = strip_attributes(&join_continuations(&normalize(src))
        .lines()
        .filter(|l| !l.trim_start().starts_with('#'))
        .collect::<Vec<_>>()
        .join("\n"));
    let words: Vec<&str> = t.split(|c: char| c.is_whitespace()).filter(|w| !w.is_empty()).collect();
    let mut v = Vec::new();
    for (k, w) in words.iter().enumerate() {
        let kw = w.trim_start_matches(|c: char| c == ']' || c == '[' || c == ';' || c == '}');
        if !matches!(kw, "vertex" | "fragment" | "kernel") {
            continue;
        }
        // Statement start: previous token ends a statement/attribute, or none.
        let prev_ok = k == 0 || {
            let p = words[k - 1];
            p.ends_with(';') || p.ends_with('}') || p.ends_with("]]") || p.starts_with('#') || p.ends_with('{')
        };
        if !prev_ok {
            continue;
        }
        for w2 in &words[k + 1..(k + 6).min(words.len())] {
            if let Some((name, _)) = w2.split_once('(') {
                let name = name.rsplit(|c: char| !(c.is_alphanumeric() || c == '_')).next().unwrap_or("");
                if !name.is_empty() {
                    v.push(name.to_string());
                }
                break;
            }
        }
    }
    v.sort_unstable();
    v.dedup();
    v
}

/// Removes every `[[ ... ]]` span (attributes never nest in MSL).
pub fn strip_attributes(t: &str) -> String {
    let mut o = String::with_capacity(t.len());
    let mut rest = t;
    while let Some(i) = rest.find("[[") {
        o.push_str(&rest[..i]);
        match rest[i..].find("]]") {
            Some(j) => {
                o.push(' ');
                rest = &rest[i + j + 2..];
            }
            None => {
                rest = &rest[i..];
                break;
            }
        }
    }
    o.push_str(rest);
    o
}

/// N01-R3-05: a backslash-newline continues a (preprocessor) line; join it
/// before whole `#` lines are dropped so no macro tail leaks into the tokens.
pub fn join_continuations(t: &str) -> String {
    t.replace("\\\r\n", " ").replace("\\\n", " ")
}

/// Form for the equal-distance order rule: no whitespace, no parentheses, so
/// `(distance == closest) && (candidate < index)` matches (N01-R3-05).
pub fn order_key(t: &str) -> String {
    t.chars().filter(|c| !c.is_whitespace() && *c != '(' && *c != ')').collect()
}

/// Byte offsets of `text` that are code (not inside "..." or '...').
fn code_mask(t: &str) -> Vec<bool> {
    let b = t.as_bytes();
    let mut m = vec![true; b.len()];
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'"' || b[i] == b'\'' {
            let q = b[i];
            let s = i;
            i += 1;
            while i < b.len() && b[i] != q {
                i += if b[i] == b'\\' { 2 } else { 1 };
            }
            let e = (i + 1).min(b.len());
            for x in &mut m[s..e] {
                *x = false;
            }
            i = e;
        } else {
            i += 1;
        }
    }
    m
}

/// Balanced `open..close` span starting at byte `at` (which must be `open`),
/// ignoring brackets inside literals. Returns the inclusive slice range.
fn balanced(t: &str, mask: &[bool], at: usize, open: u8, close: u8) -> Option<(usize, usize)> {
    let b = t.as_bytes();
    if b.get(at) != Some(&open) {
        return None;
    }
    let mut d = 0i32;
    for j in at..b.len() {
        if !mask[j] {
            continue;
        }
        if b[j] == open {
            d += 1;
        } else if b[j] == close {
            d -= 1;
            if d == 0 {
                return Some((at, j + 1));
            }
        }
    }
    None
}

fn is_ident(c: u8) -> bool {
    c.is_ascii_alphanumeric() || c == b'_'
}

/// Body of the `reflectedHit` definition (balanced braces), if any. The name
/// must stand alone (N01-R4-05: `my_reflectedHit` is not it) and literals are
/// skipped.
pub fn reflected_body(t: &str) -> Option<&str> {
    let mask = code_mask(t);
    let b = t.as_bytes();
    let mut from = 0;
    while let Some(i) = t[from..].find("reflectedHit(") {
        let at = from + i;
        from = at + "reflectedHit".len();
        if !mask[at] || (at > 0 && is_ident(b[at - 1])) {
            continue;
        }
        let (_, pe) = balanced(t, &mask, from, b'(', b')')?;
        let k = pe + t[pe..].len() - t[pe..].trim_start().len();
        if b.get(k) == Some(&b'{') {
            let (s, e) = balanced(t, &mask, k, b'{', b'}')?;
            return Some(&t[s..e]);
        }
    }
    None
}

/// First `kw(` call in `body` whose name stands alone: (args range, end).
fn call(body: &str, mask: &[bool], kw: &str) -> Option<((usize, usize), usize)> {
    let b = body.as_bytes();
    let mut from = 0;
    while let Some(i) = body[from..].find(kw) {
        let at = from + i;
        from = at + kw.len();
        if !mask[at] || (at > 0 && is_ident(b[at - 1])) {
            continue;
        }
        let mut k = at + kw.len();
        while k < b.len() && b[k].is_ascii_whitespace() {
            k += 1;
        }
        if let Some(r) = balanced(body, mask, k, b'(', b')') {
            return Some((r, r.1));
        }
    }
    None
}

/// J01-R3-03 / N01-R4-05 (opt-in, SKYARC_ORDER_SCOPE=strict): the order rule
/// must be inside the balanced block of `while (query.next()) { ... }` in the
/// `reflectedHit` definition, `nativeScene` must be an argument of the
/// `query.reset(...)` call that precedes that loop, and no constant-false
/// guard (parentheses ignored) may appear in the body or `#if 0` in the file.
pub fn order_scope(v: &str) -> Result<(), String> {
    let t = join_continuations(v);
    let fk = order_key(&t);
    if fk.contains("#if0") || fk.contains("#iffalse") {
        return Err("strict: #if 0 present".into());
    }
    let body = reflected_body(&t).ok_or("strict: no reflectedHit definition")?;
    let key = order_key(body);
    for dead in ["iffalse", "if0&&", "if0||", "if0{", "if0;", "whilefalse", "while0", "false&&", "&&false", "0&&"] {
        let hit = match dead {
            "0&&" => key.match_indices("0&&").any(|(i, _)| i == 0 || !is_ident(key.as_bytes()[i - 1]) && key.as_bytes()[i - 1] != b'.'),
            _ => key.contains(dead),
        };
        if hit {
            return Err(format!("strict: constant-false guard {dead:?} in reflectedHit"));
        }
    }
    let mask = code_mask(body);
    let (reset_args, reset_end) = call(body, &mask, "query.reset").ok_or("strict: no query.reset in reflectedHit")?;
    let args = &body[reset_args.0 + 1..reset_args.1 - 1];
    if !args.split(|c: char| !(c.is_alphanumeric() || c == '_')).any(|w| w == "nativeScene") {
        return Err("strict: query.reset without nativeScene argument".into());
    }
    // `while (query.next())` after the reset, then its balanced block.
    let mut from = reset_end;
    loop {
        let ((cs, ce), _) = call(&body[from..], &code_mask(&body[from..]), "while")
            .ok_or("strict: no while(query.next()) loop after query.reset")?;
        let cond = order_key(&body[from + cs..from + ce]);
        let after = from + ce;
        if cond == "query.next" {
            let rest = &body[after..];
            let k = after + rest.len() - rest.trim_start().len();
            let (bs, be) = balanced(body, &mask, k, b'{', b'}').ok_or("strict: hit loop has no braced block")?;
            return if order_key(&body[bs..be]).contains(ORDER) {
                Ok(())
            } else {
                Err("strict: equal-distance order not inside the hit loop".into())
            };
        }
        from = after;
    }
}

/// Whitespace-free form for token-level comparisons.
pub fn squash(t: &str) -> String {
    t.chars().filter(|c| !c.is_whitespace()).collect()
}

/// Equal-distance lower-id order, compared without whitespace (N01-R2-07).
const ORDER: &str = "distance==closest&&candidate<index";

/// Hard rejects: binding-visible structure the app relies on, judged on
/// comment-free text. Soft warnings (count changes the author must explain)
/// are returned as text.
pub fn validate(bytes: &[u8], a: &str) -> Result<String, String> {
    validate_scoped(bytes, a, false)
}

/// `strict` adds the J01-R3-03 function-scope order check when A has one.
pub fn validate_scoped(bytes: &[u8], a: &str, strict: bool) -> Result<String, String> {
    let w = validate_legacy(bytes, a)?;
    if strict && order_scope(&normalize(a)).is_ok() {
        order_scope(&normalize(std::str::from_utf8(bytes).unwrap_or("")))?;
    }
    Ok(w)
}

fn validate_legacy(bytes: &[u8], a: &str) -> Result<String, String> {
    let raw = std::str::from_utf8(bytes).map_err(|_| "not utf-8".to_string())?;
    if raw.trim().is_empty() {
        return Err("empty".into());
    }
    let v = normalize(raw);
    let an = normalize(a);
    if v.trim().is_empty() {
        return Err("only comments".into());
    }
    if v.contains("flight_hit(") || v.contains("relief_hit(") {
        return Err("software tracing".into());
    }
    if v.contains("commit_triangle_intersection(") {
        return Err("commit_triangle_intersection".into());
    }
    if !v.contains("metal_raytracing") {
        return Err("no metal_raytracing".into());
    }
    for name in ["nativeScene", "nativeRelief", "nativeVehicle"] {
        let s = format!("primitive_acceleration_structure {name}");
        if an.contains(&s) && !v.contains(&s) {
            return Err(format!("missing {name}"));
        }
    }
    if order_key(&an).contains(ORDER) && !order_key(&v).contains(ORDER) {
        return Err("missing equal-distance id order".into());
    }
    let have = entries(raw);
    for e in entries(a) {
        if have.binary_search(&e).is_err() {
            return Err(format!("missing entry {e}"));
        }
    }
    let mut warn = String::new();
    for pat in [
        "tracer.intersect(",
        "opaque.intersect(",
        "intersection_query<triangle_data>",
        "accept_any_intersection(true)",
        "forced_opacity::non_opaque",
    ] {
        let (x, y) = (an.matches(pat).count(), v.matches(pat).count());
        if x != y {
            let _ = write!(warn, " warn:{}={y}/A{x}", pat.trim_end_matches('('));
        }
        let r = raw.matches(pat).count();
        if r != y {
            let _ = write!(warn, " warn:{}-in-comments={}", pat.trim_end_matches('('), r as i64 - y as i64);
        }
    }
    Ok(warn)
}

// --- SHA-256 (FIPS 180-4), no dependency --------------------------------
const K: [u32; 64] = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

pub fn sha256_hex(data: &[u8]) -> String {
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];
    let mut msg = data.to_vec();
    let bits = (data.len() as u64).wrapping_mul(8);
    msg.push(0x80);
    while msg.len() % 64 != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bits.to_be_bytes());
    let mut w = [0u32; 64];
    for block in msg.chunks_exact(64) {
        for (i, c) in block.chunks_exact(4).enumerate() {
            w[i] = u32::from_be_bytes([c[0], c[1], c[2], c[3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ (!e & g);
            let t1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        for (x, y) in h.iter_mut().zip([a, b, c, d, e, f, g, hh]) {
            *x = x.wrapping_add(y);
        }
    }
    h.iter().map(|x| format!("{x:08x}")).collect()
}
