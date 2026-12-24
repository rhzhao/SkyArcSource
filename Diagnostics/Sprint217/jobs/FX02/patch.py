"""FX02. Apply LBND to one private Build 217 Arc07 / Arc49 / drone host copy.

Port of bench/render030/LBND. The inserted Rust is byte-for-byte unchanged.
Set SKYARC_LBND=1 before building the scene to apply the refined Day/Dusk tables.
Set SKYARC_LBND_AUDIT=1 for statistics only. With LBND off it retains the original
output. Both switches default to off. Do not time an audit run.
"""
import hashlib
from pathlib import Path

REL = "graphics/src/apple/trace.rs"
KEYS = ("LBND",)
SHA_IN = "b372c98bc9496ddc982bd0de1a653be0d09d507bed3bdfe0374c65157c788960"
MARK = "// LBND-217: conservative receiver-cell intervals"
OLD = """        let day = project(TimeOfDay::Day.sun());
        let dusk = project(TimeOfDay::Dusk.sun());
"""
NEW = r"""        let day_sun = TimeOfDay::Day.sun();
        let dusk_sun = TimeOfDay::Dusk.sun();
        let mut day = project(day_sun);
        let mut dusk = project(dusk_sun);

        // LBND-217: conservative receiver-cell intervals. Only this scene's
        // immutable triangle superset participates. Never use reflection shells.
        let opt_in = |key: &str| {
            std::env::var_os(key).as_deref() == Some(std::ffi::OsStr::new("1"))
        };
        let enabled = opt_in("SKYARC_LBND");
        let audit = opt_in("SKYARC_LBND_AUDIT");
        if enabled || audit {
            let refine = |sun: Vec3, old: &mut [u16], period: &str| {
                // An invalid input leaves the entire original channel intact.
                if !sun.is_finite() || sun.y <= 0. || sun.abs().max_element() > 1. {
                    if audit {
                        eprintln!("LBND period={period} fallback=direction");
                    }
                    return;
                }
                // A hit requires |64*q - t*d| <= 64 on both horizontal axes.
                // q is caster minus receiver. Use closed intervals, expand by
                // 1 m, and round the direction outwards in units of 1/4096.
                // t in [0,1152] covers the actual [.58,1150] query. Each
                // component is <= 1, so |q| <= 20 covers every possible pair.
                const SCALE: i32 = 4096;
                const LIMIT: i32 = 1152;
                let slab = |d: f32, q: i32| {
                    let center = (if d < 0. { -q } else { q }) * 64;
                    let hi = center + 65;
                    if hi < 0 {
                        return (1, 0);
                    }
                    let v = (d.abs() * SCALE as f32) as i32;
                    let start = (center - 65).max(0) * SCALE / (v + 1);
                    let end = if v > 1 {
                        ((hi * SCALE + v - 2) / (v - 1)).min(LIMIT)
                    } else {
                        LIMIT
                    };
                    (start, end)
                };
                let rise_q = ((sun.y * SCALE as f32) as i32 - 1).max(0);
                let mut offsets = Vec::with_capacity(128);
                for dz in -20..=20 {
                    let (z0, z1) = slab(sun.z, dz);
                    for dx in -20..=20 {
                        let (x0, x1) = slab(sun.x, dx);
                        let enter = x0.max(z0);
                        if enter <= x1.min(z1) {
                            // Integer floor of a lower bound on rise. The
                            // numerator is at most 1152*4096, well inside i32.
                            offsets.push((enter * rise_q / SCALE, dx, dz));
                        }
                    }
                }
                offsets.sort_unstable();
                let mut upper = vec![0u16; tops.len()];
                for (i, top) in tops.iter().copied().enumerate() {
                    if top <= -8. {
                        continue;
                    }
                    if !top.is_finite() || top > 32768. {
                        if audit {
                            eprintln!("LBND period={period} fallback=height");
                        }
                        return;
                    }
                    // Same .125 m triangle padding, 8 m encoding bias, plus
                    // one vertical metre. Do not subtract the .12 m ray lift.
                    let h = top.ceil() as i32 + 9;
                    let x = i as i32 % N;
                    let z = i as i32 / N;
                    for &(rise, dx, dz) in &offsets {
                        if rise >= h {
                            break;
                        }
                        let (rx, rz) = (x - dx, z - dz);
                        if (20..N - 20).contains(&rx) && (20..N - 20).contains(&rz) {
                            let slot = &mut upper[idx(rx, rz)];
                            *slot = (*slot).max((h - rise).min(4095) as u16);
                        }
                    }
                }
                // Compare only complete interior cells. Keep the original
                // 20-cell guard and final packing below, including saturation.
                let mut lowered = 0usize;
                let mut to_zero = 0usize;
                let mut wider = 0usize;
                let mut max_drop = 0u16;
                let mut before = [0usize; 4];
                let mut after = [0usize; 4];
                for z in 20..N - 20 {
                    for x in 20..N - 20 {
                        let i = idx(x, z);
                        let base = old[i];
                        let next = base.min(upper[i]);
                        if audit {
                            lowered += usize::from(next < base);
                            to_zero += usize::from(next == 0 && base != 0);
                            wider += usize::from(upper[i] > base);
                            max_drop = max_drop.max(base - next);
                            for (k, y) in [0u16, 25, 100, 250].iter().copied().enumerate() {
                                before[k] += usize::from(base > y + 8);
                                after[k] += usize::from(next > y + 8);
                            }
                        }
                        if enabled {
                            old[i] = next;
                        }
                    }
                }
                if audit {
                    eprintln!(
                        "LBND period={period} enabled={enabled} interior={} offsets={} lowered={lowered} to_zero={to_zero} raw_wider={wider} max_drop={max_drop} y_0_25_100_250_old={before:?} y_0_25_100_250_new={after:?}",
                        (N - 40) * (N - 40), offsets.len()
                    );
                }
            };
            refine(day_sun, &mut day, "day");
            refine(dusk_sun, &mut dusk, "dusk");
        }
"""


def apply(root: Path, key="LBND"):
    if key not in KEYS:
        raise ValueError("unknown LBND key")
    folder = Path(root).resolve(strict=True)
    sprint = Path("/Volumes/SkyArcStorage/Diagnostics/Sprint217")
    protected = (Path("/Volumes/SkyArcStorage/Workspace/SkyArcEngine"),
                 sprint / "frozen", sprint / "proof", sprint / "stock/frozen",
                 sprint / "stock/lab")
    ancestors = {str(path).casefold() for path in (folder, *folder.parents)}
    if any(str(p).casefold() in ancestors for p in protected):
        raise ValueError("LBND refuses project, frozen, proof and shared lab inputs")
    file = folder / REL
    if file.resolve(strict=True) != file or not file.is_file() or file.stat().st_nlink != 1:
        raise ValueError("LBND needs a private regular copy")
    raw = file.read_bytes()
    text = raw.decode("utf-8")
    if MARK in text:
        raise ValueError("LBND already applied")
    if hashlib.sha256(raw).hexdigest() != SHA_IN:
        raise ValueError("LBND unexpected trace.rs digest")
    if text.count(OLD) != 1 or text.count("pub fn sun_bounds(") != 1:
        raise ValueError("LBND non-unique projector anchors")
    start = text.index("pub fn sun_bounds(")
    if not start < text.index(OLD) < text.index("fn add_terrain(", start):
        raise ValueError("LBND anchor outside sun_bounds")
    updated = text.replace(OLD, NEW, 1).encode()
    file.write_bytes(updated)
    return {REL: (SHA_IN, hashlib.sha256(updated).hexdigest())}
