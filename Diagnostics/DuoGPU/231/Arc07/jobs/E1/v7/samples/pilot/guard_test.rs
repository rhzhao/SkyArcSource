mod nora {
    pub const PHOTOS: [usize;5] = [150,264,429,504,549];
}
include!("guard_generated.rs");
mod hash { include!("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/E1/v7/sha232.rs"); }

fn tokens(s: &str) -> Vec<String> {
    s.split_ascii_whitespace().map(str::to_owned).collect()
}
const TWO:&str="app --quality 1 --duo nora-photos --run ArcF232-F-VALID232 --only-period 0 --experiment219 F --settle-photos225 --capture232 two60";
#[test]
fn allowed_profiles() {
    let day=Capture232::parse(&tokens(TWO)).unwrap().unwrap();
    assert_eq!(day.name(), "two60");
    let dusk=Capture232::parse(&tokens(&TWO.replace("period 0","period 1").replace("two60","fixed"))).unwrap().unwrap();
    assert_eq!(dusk.name(),"fixed");
    assert_eq!(Capture232::parse(&tokens(&TWO.replace("219 F","219 FN").replace("232-F-","232-FN-"))), Ok(Some(day)));
    for mode in [day, dusk] {
        let read = (0..630).filter(|&i| !mode.names(i).is_empty()).collect::<Vec<usize>>();
        let total = read.iter().map(|&i| mode.names(i).len()).sum::<usize>();
        assert_eq!(read.len(),mode.count());
        match mode {
            Capture232::Two60 => {
                assert_eq!(read, [150].into_iter().chain(228..=287).chain([429]).chain(459..=518).chain([549]).collect::<Vec<_>>());
                assert_eq!(total,125);
                assert_eq!(mode.names(264),["Nora-02.png","Motion/frame-0264.png"]);
                assert_eq!(mode.names(504),["Nora-04.png","Motion/frame-0504.png"]);
            }
            Capture232::Fixed => {
                assert_eq!(read,nora::PHOTOS);
                assert_eq!(total,5);
            }
        }
    }
}
#[test]
fn reject_crossovers() {
    for (old, bad) in [
        ("period 0","period 1"),("two60","fixed"),("two60","228-287,459-518"),
        ("two60","228-287"),("two60",""),("two60","two60 --motion219 0-1"),
        ("two60","two60 --capture232 two60"),("two60","two60 --experiment219 F"),
        ("--capture232 two60","--capture232=two60"),("--capture232 two60",""),
        ("--capture232 two60","--motion 228-259"),("nora-photos","nora"),
        ("nora-photos","nora-stages"),("nora-photos","timing"),("nora-photos","photos"),
        ("ArcF232-F-","ArcF231-F-"),("ArcF232-F-","ArcF232-FN-"),("VALID232","../fail"),("ArcF232-F-VALID232","--run"),("quality 1","quality 2"),
        ("219 F","219 GP"),("219 F","219 A"),("219 F","219 FW"),("219 F","219 FN2"),
        ("--settle-photos225",""),("two60","two60 --map"),("two60","two60 --arc49"),
        ("two60","two60 --meter-recover"),("two60","two60 --gp219-plane test"),
        ("two60","two60 --rt-off"),("two60","two60 --v3-hiz"),("two60","two60 --diag219 load"),
        ("two60","two60 --ablate f"),("two60","two60 --preview"),("two60","two60 --drone"),
    ] {
        let argv=tokens(&TWO.replace(old,bad));
        assert!(Capture232::parse(&argv).is_err(), "{argv:?}");
    }
}
#[test]
fn no_recording() {
    assert_eq!(Capture232::parse(&tokens("app")),Ok(None));
    for arm in ["F","FN"] {
        let line=format!("app --quality 1 --duo nora --run ArcF232-{arm}-NO --only-period 0 --experiment219 {arm}");
        assert_eq!(Capture232::parse(&tokens(&line)),Ok(None));
        assert!(Capture232::parse(&tokens(&(line+" --capture232 two60"))).is_err());
    }
}
#[test]
fn frozen_hash_compat() {
    assert_eq!(hash::sha256_hex(b"abc"),"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
}
