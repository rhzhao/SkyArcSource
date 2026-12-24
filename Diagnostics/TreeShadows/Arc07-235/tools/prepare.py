from pathlib import Path
def change(file,a,b):
 p=Path(file);s=p.read_text()
 assert s.count(a)==1,(file,a)
 p.write_text(s.replace(a,b))
change('Cargo.lock','version = "0.10.39"','version = "0.10.40"')
change('graphics/Cargo.toml','version = "0.10.39"','version = "0.10.40"')
change('graphics/Cargo.toml','[dependencies]','[package.metadata.skyarc]\ndev_build = 235\napple_build = 236\n\n[dependencies]')
change('graphics/Info.plist','0.10.39','0.10.40')
change('graphics/Info.plist','<string>233</string>','<string>235</string>')
change('platform/Apple/build-native.sh','p=dict(CFBundleExecutable=',r'''build=re.search(r'^apple_build = "?' + r'(\d+)"?$',open('graphics/Cargo.toml').read(),re.M)[1]
p=dict(CFBundleExecutable=''')
change('platform/Apple/build-native.sh','CFBundleVersion="234"','CFBundleVersion=build')
change('graphics/build.rs','fn main() {','''fn main() {
    println!("cargo:rerun-if-changed=Cargo.toml");
    println!("cargo:rerun-if-changed=Info.plist");
    let manifest = include_str!("Cargo.toml");
    for key in ["dev_build", "apple_build"] {
        let value = manifest.lines()
            .find_map(|l| l.strip_prefix(&format!("{key} = ")))
            .expect("missing SkyArc build number")
            .parse::<u32>().expect("invalid SkyArc build number");
        if key == "dev_build" {
            let plist = include_str!("Info.plist");
            assert!(plist.contains(&format!("<key>CFBundleVersion</key><string>{value}</string>")));
            assert!(plist.contains(&format!("<key>CFBundleShortVersionString</key><string>{}</string>", env!("CARGO_PKG_VERSION"))));
        }
        println!("cargo:rustc-env=SKYARC_{}={value}", key.to_uppercase());
    }''')
change('graphics/src/lib.rs','mod harbour;','''mod harbour;

/// The debug overlay and both bundle packagers use the same build metadata.
#[cfg(any(feature = "dev", feature = "apple-native"))]
pub(crate) fn build_label() -> &'static str {
    if cfg!(feature = "apple-native") {
        concat!("A1 ", env!("CARGO_PKG_VERSION"), " · Build ", env!("SKYARC_APPLE_BUILD"))
    } else {
        concat!("DEV ", env!("CARGO_PKG_VERSION"), " / BUILD ", env!("SKYARC_DEV_BUILD"))
    }
}''')
change('graphics/src/hud.rs','        let heading = state[86]', '''        d.text(w - 207., 77., 12., WHITE, crate::build_label());
        let heading = state[86]''')
change('graphics/src/hud.rs','        let f = s.cur();','''        let f = s.cur();
        if s.is_quad() || settings.camera == 7 {
            d.glyph([w - 217., 22., 198., 27.], PANEL, -1.);
            d.text(w - 207., 30., 12., WHITE, crate::build_label());
        }''')
change('crates/sky-host/src/lib.rs','state.inputs = Vec::new().into_iter();','state.inputs = Vec::new().into_iter();\n            state.flight.set_interactive(true);')
