// Applied to the result of city_bounds::prepare, never its input. No changes
// to grid policy, address calculations, bindings or the source revision guard.
use std::borrow::Cow;

pub(super) fn derived(scene: Cow<'_, str>) -> Cow<'_, str> {
    #[cfg(test)]
    let option = std::env::var("SKY261_D7").ok();
    #[cfg(test)]
    let choice = option.as_deref();
    #[cfg(not(test))]
    let choice = option_env!("SKY261_D7");

    let (near, cap, round, axial) = match choice {
        Some("near") if cfg!(test) => (true, false, false, false),
        Some("cap") if cfg!(test) => (false, true, false, false),
        Some("both") => (true, true, false, false),
        Some("round") => (true, true, true, false),
        Some("axial") => (true, true, true, true),
        _ => return scene,
    };
    // Fail closed on disabled bounds, a rejected layout, source drift or a
    // conflicting probe. Do not make a fallback look like a successful trial.
    let vapour = include_str!("../../shaders/vapour.wgsl");
    let Some(i) = vapour.find("struct Eddy{") else {
        eprintln!("D7 inactive: missing Eddy declaration");
        return scene;
    };
    let original = &vapour[i..];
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
    let body = if axial {
        include_str!("../../shaders/d7_axial.wgsl")
    } else {
        include_str!("../../shaders/d7_round.wgsl")
    };
    let eddy = format!(
        "const D7_NEAR:bool={near};\nconst D7_CAP:bool={cap};\nconst D7_ROUND:bool={round};\n{body}"
    );
    #[cfg(test)]
    eprintln!("D7 active mode={} after city bounds", choice.unwrap());
    scene.replacen(original, &eddy, 1).into()
}
