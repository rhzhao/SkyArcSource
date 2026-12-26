//! Shared selection before KOVIK005 decode and before GPU publication.
//! C1 and B1 have known parsers. C6 reserves the stream for any live selector.
pub(crate) fn active_cluster(value: &str) -> bool {
    let number = match value.as_bytes().first() {
        Some(b'g' | b'c') => &value[1..],
        Some(b'1') if value == "1" => value,
        _ => return false,
    };
    number
        .parse::<f32>()
        .is_ok_and(|t| t == 0. || (0.001..=10_000.).contains(&t))
}

pub(crate) fn select(value: &str, c: &str, b: &str) -> Option<&'static str> {
    if active_cluster(b)
        || matches!(
            c,
            "d04" | "near" | "plane" | "plane_strict" | "compact" | "compact_strict" | "decode"
        )
    {
        return None;
    }
    Some(match value {
        "auto" => "auto",
        "local" => "local",
        "corner" => "corner",
        "decode" => "decode",
        "decode_corner" => "decode_corner",
        "decode_local" => "decode_local",
        "decode_tile" => "decode_tile",
        "decode_plane" => "decode_plane",
        _ => return None,
    })
}

// Normalize only the cross-route "off" vocabulary. C1 and B switches
// continue to use their actual parsers, including case and range checks.
pub(crate) fn enabled(v: &str) -> bool {
    let v = v.trim();
    !["", "0", "base", "off", "false", "none"]
        .iter()
        .any(|x| v.eq_ignore_ascii_case(x))
}
pub(crate) fn requested(key: &str) -> bool {
    std::env::var(key).is_ok_and(|v| enabled(&v))
}
fn base_requested(b: &str, base: &str, batch: &str) -> bool {
    active_cluster(b) && base == "only" && matches!(batch, "" | "0" | "1")
}
pub(crate) fn base_only() -> bool {
    base_requested(
        &setting("SKY261_B"),
        &setting("SKY261_B_BASE"),
        &setting("SKY261_B_BATCH"),
    )
}
fn setting(key: &str) -> String {
    std::env::var(key).unwrap_or_default()
}
pub(crate) fn mode() -> Option<&'static str> {
    let value = std::env::var("SKY261_C4").ok()?;
    let c = setting("SKY261_C");
    let b = setting("SKY261_B");
    let base_only = base_requested(&b, &setting("SKY261_B_BASE"), &setting("SKY261_B_BATCH"));
    let c6 = ["SKY261_C6_PAGE", "SKY261_C6_KEY", "SKY261_C6"]
        .into_iter()
        .find(|k| requested(k));
    let result = if c6.is_some() {
        None
    } else {
        select(&value, &c, if base_only { "" } else { &b })
    };
    #[cfg(all(test, target_os = "macos"))]
    if result.is_none() && setting("SKY261_C4_TRACE") == "1" {
        eprintln!("C4 inactive requested={value:?} C={c:?} B={b:?} C6={c6:?}");
    }
    result
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn base_only_leaves_districts_to_c4() {
        for b in ["1", "g0", "g2", "c1e2"] {
            for n in ["", "0", "1"] {
                assert!(base_requested(b, "only", n));
            }
            for n in ["2", "8", "invalid"] {
                assert!(!base_requested(b, "only", n));
            }
            assert!(!base_requested(b, "1", "1"));
        }
        assert!(!base_requested("gNaN", "only", "1"));
    }
    #[test]
    fn ignores_misspelled_options_but_yields_to_active_modes() {
        for c in ["", "0", "base", "off", "d4", "Plane", "foo"] {
            for b in [
                "", "1x", "G1", "gNaN", "g-2", "g0.0005", "g10001", "c", "6", "é",
            ] {
                assert_eq!(select("local", c, b), Some("local"));
                assert_eq!(select("decode_local", c, b), Some("decode_local"));
            }
        }
        for c in [
            "d04",
            "near",
            "plane",
            "plane_strict",
            "compact",
            "compact_strict",
            "decode",
        ] {
            assert_eq!(select("decode_tile", c, ""), None);
        }
        for b in ["1", "g0", "c0", "g1", "g0.001", "c10000", "c1e3"] {
            assert_eq!(select("local", "", b), None);
            assert_eq!(select("decode_tile", "", b), None);
        }
        assert_eq!(select("unknown", "", ""), None);
    }
}
