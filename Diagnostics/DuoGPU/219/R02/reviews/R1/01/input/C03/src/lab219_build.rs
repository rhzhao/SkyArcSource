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
    let out = std::path::PathBuf::from(std::env::var_os("OUT_DIR").unwrap());
    let root = std::path::PathBuf::from(std::env::var_os("CARGO_MANIFEST_DIR").unwrap());
    let off = matches!(
        std::env::var("SKYARC_EXPERIMENT219").as_deref(),
        Ok("off") | Ok("0") | Ok("OFF")
    );
    let native = cfg!(feature = "apple-native");
    let (table, manifest) = build(&root.join("src/apple/bench219"), &out, native, off);
    fs::write(out.join("lab219_table.rs"), table).unwrap();
    fs::write(out.join("lab219_manifest.txt"), &manifest).unwrap();
    for line in manifest.lines().filter(|l| l.starts_with("reject")) {
        println!("cargo:warning=Duo219 {line}");
    }
}

/// Returns (Rust table, manifest text). Writes accepted copies to
/// `out/bench219/<ARM>/<lib>.metal`. Pure apart from those files.
pub fn build(dir: &Path, out: &Path, native: bool, off: bool) -> (String, String) {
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
    let mut man = format!("state {state}\n");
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
                match validate(&bytes, a) {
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

/// Lines that start an MSL entry point in the naga output: `vertex T name(`.
pub fn entries(src: &str) -> Vec<&str> {
    let mut v: Vec<&str> = src
        .lines()
        .filter_map(|l| {
            let rest = l
                .strip_prefix("vertex ")
                .or_else(|| l.strip_prefix("fragment "))
                .or_else(|| l.strip_prefix("kernel "))?;
            let name = rest.split('(').next()?.split_whitespace().last()?;
            Some(name)
        })
        .collect();
    v.sort_unstable();
    v.dedup();
    v
}

/// Hard rejects: binding-visible structure the app relies on. Soft warnings
/// (count changes the variant author must explain) are returned as text.
pub fn validate(bytes: &[u8], a: &str) -> Result<String, String> {
    let v = std::str::from_utf8(bytes).map_err(|_| "not utf-8".to_string())?;
    if v.trim().is_empty() {
        return Err("empty".into());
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
        if a.contains(&s) && !v.contains(&s) {
            return Err(format!("missing {name}"));
        }
    }
    let have = entries(v);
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
        let (x, y) = (a.matches(pat).count(), v.matches(pat).count());
        if x != y {
            let _ = write!(warn, " warn:{}={y}/A{x}", pat.trim_end_matches('('));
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
