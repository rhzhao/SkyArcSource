// Keep the validated grid and its reader unchanged. Specialize the historical
// condensation entry points after prepare, before any page or lighting variants.
use std::borrow::Cow;

pub(super) fn derived(scene: Cow<'_, str>) -> Cow<'_, str> {
    const VAPOUR: &str = include_str!("../../shaders/vapour.wgsl");
    const EDDY: &str = include_str!("../../shaders/d7_fixed.wgsl");
    let Some(i) = VAPOUR.find("struct Eddy{") else {
        eprintln!("D7 inactive: missing Eddy declaration");
        return scene;
    };
    let original = &VAPOUR[i..];
    if scene.matches("const CITY_BOUNDS:bool=true;\n").count() != 1
        || scene.matches("const CITY_BOUNDS:").count() != 1
        || scene.matches(original).count() != 1
        || scene.matches("struct Eddy{").count() != 1
        || scene.matches("fn eddy_vs(").count() != 1
        || scene.matches("fn eddy_fs(").count() != 1
        || scene.contains("D7_")
    {
        eprintln!("D7 inactive: city bounds off or unexpected Eddy source");
        return scene;
    }
    #[cfg(test)]
    eprintln!("D7 active mode=round after city bounds");
    scene.replacen(original, EDDY, 1).into()
}
