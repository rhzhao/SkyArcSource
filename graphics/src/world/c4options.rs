//! Authoritative C4 dispatch for the GPU upload and KOVIK005 decode paths.
//! Match the selectors accepted by the other experiments. Unrecognized
//! settings do not silently switch off an otherwise valid C4 request.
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
        _ => return None,
    })
}

pub(crate) fn mode() -> Option<&'static str> {
    let value = std::env::var("SKY261_C4").ok()?;
    let c = std::env::var("SKY261_C").unwrap_or_default();
    let b = std::env::var("SKY261_B").unwrap_or_default();
    let result = select(&value, &c, &b);
    #[cfg(all(test, target_os = "macos"))]
    if result.is_none() && std::env::var("SKY261_C4_TRACE").as_deref() == Ok("1") {
        eprintln!("C4 inactive requested={value:?} C={c:?} B={b:?}");
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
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
