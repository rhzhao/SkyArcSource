//! Install Dev 294's wing trails in the frozen native main libraries.
pub(super) fn apply(src: &str) -> String {
    const TRAIL: &str = include_str!("src/apple/msl/trail294.metal");
    // Preserve the input descriptor and all code outside the two stages.
    // Raster and RT libraries use different generated local names.
    let (before, stages) = src
        .split_once("struct eddy_vsOutput {")
        .expect("missing eddy output");
    let (vertex, fragment) = stages
        .split_once("fragment eddy_fsOutput eddy_fs(")
        .expect("missing eddy fragment");
    let (_, after) = fragment
        .split_once("\n}\n")
        .expect("unterminated eddy fragment");
    assert!(
        !src.contains("D7_TRAIL_7")
            && src.matches(" eddy_vs(").count() == 1
            && src.matches(" eddy_fs(").count() == 1
            && vertex.contains("vertex eddy_vsOutput eddy_vs(")
            && vertex.matches("\n}\n").count() == 1
            && after.trim_start().starts_with("struct air_vsInput {"),
        "unexpected native eddy source"
    );
    [before, TRAIL, after].concat()
}
