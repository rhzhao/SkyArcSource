from patchlib import change,Path
f='src/lib.rs'
s=Path(f).read_text()
change(f,s[s.index('/// The debug overlay'):s.index('pub mod hud;')],'''/// Keep the ASCII flight atlas independent of any co-compiled native UI.
#[cfg(feature = "dev")]
pub(crate) fn dev_build_label() -> &'static str {
    concat!("DEV ", env!("CARGO_PKG_VERSION"), " / BUILD ", env!("SKYARC_DEV_BUILD"))
}
#[cfg(feature = "apple-native")]
pub(crate) fn build_label() -> &'static str {
    concat!("A1 ", env!("CARGO_PKG_VERSION"), " · Build ", env!("SKYARC_APPLE_BUILD"))
}
#[cfg(all(test, feature = "dev"))]
#[test]
fn dev_hud_has_its_own_ascii_build() {
    assert!(dev_build_label().bytes().all(|b| (32..127).contains(&b)));
    assert!(dev_build_label().ends_with(env!("SKYARC_DEV_BUILD")));
    #[cfg(feature = "apple-native")]
    assert_ne!(dev_build_label(), build_label());
}
#[cfg(feature="dev")]
''')
change('src/hud.rs','crate::build_label()', 'crate::dev_build_label()',2)
f='src/world/vessels.rs'
change(f,'''    let start = data.len();
    let grid = start + 1 + ships.len();''','''    if ships.is_empty() || bake == Bake::Night {
        data.push([0.;4]);
        return;
    }
    let start = data.len();
    let grid = start + 1 + ships.len();''')
change(f,'''    if ships.is_empty() || bake == Bake::Night {
        return;
    }
    data.extend''','''    data.extend''')
change(f,'''        let mut flags = [false; 2];''','''        let mut night = vec![];
        append(&mut night, &m.vessels, Bake::Night);
        assert_eq!(night, [[0.;4]]);
        let mut flags = [false; 2];''')
change(f,'''    let mut cells = std::collections::BTreeMap::<usize, Vec<usize>>::new();''','''    let mut cells = std::collections::BTreeMap::<usize, Vec<usize>>::new();
    let mut ceiling = 0_f32;''')
change(f,'''        for day in [true, false] {'''.replace('        for','\n        for'),'''
        ceiling = ceiling.max(ship.high.y);
        for day in [true, false] {''')
change(f,'''    data.resize(grid + SIDE * SIDE, [0.; 4]);''','''    data[start][3] = ceiling;
    data.resize(grid + SIDE * SIDE, [0.; 4]);''')
