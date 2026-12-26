// Mac Dev, after city_bounds::prepare. Keep the original city policy
// and reject diagnostic-mode substitution even on a correctly named copy.
use std::borrow::Cow;

pub(super) fn derived(scene: Cow<'_, str>) -> Cow<'_, str> {
    const VAPOUR: &str = include_str!("../../shaders/vapour.wgsl");
    const EDDY: &str = include_str!("../../shaders/d7_wake.wgsl");
    #[cfg(test)]
    if std::env::var_os("SKY_CITY_BOUNDS").is_some_and(|v| v != "0" && v != "1")
        || std::env::var_os("SKY261_D7").is_some()
    {
        eprintln!("D7 inactive: invalid mode or injected city bounds test");
        return scene;
    }
    let Some(i) = VAPOUR.find("struct Eddy{") else {
        eprintln!("D7 inactive: missing Eddy declaration");
        return scene;
    };
    let original = &VAPOUR[i..];
    if scene.matches(original).count() != 1
        || scene.matches("struct Eddy{").count() != 1
        || scene.matches("fn eddy_vs(").count() != 1
        || scene.matches("fn eddy_fs(").count() != 1
        || scene.contains("D7_")
        || !EDDY.starts_with("// D7_TRAIL_7\n")
    {
        eprintln!("D7 inactive: unexpected Eddy source");
        return scene;
    }
    #[cfg(test)]
    eprintln!("D7 active mode=trail after city bounds");
    scene.replacen(original, EDDY, 1).into()
}
