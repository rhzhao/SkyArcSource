pub fn identify(lib: u8, kind: &str) -> (&'static str, &'static str) {
    match (lib,kind) {
        (1,"S07") => ("a1c40ab0d6b729c5de1e8b0ada2503a9a24d76ddb900ce075f0e0e542a4225aa",include_str!("S07/hardware.metal")),
        (1,"S07P") => ("31c7281ff8a95050641e22fe479f6e7b304918e517ed027bbf88bf511f15ad05",include_str!("S07P/hardware.metal")),
        (1,"S07S") => ("6949dc87713802f01f31122017bffa5407c4b50f3998a4450ac3baa656a8caaf",include_str!("S07S/hardware.metal")),
        (2,"S07") => ("71911001f2ca257433dea25dac47b137727d20bf485a1cb9706f80070cba7570",include_str!("S07/daylight.metal")),
        (2,"S07P") => ("4f0ecb2241d2cc4462a577566e9f48b1e622fb712de19644036043ba29de2697",include_str!("S07P/daylight.metal")),
        (2,"S07S") => ("79bb0c5d45c66a0c483e8099fb6f896b4d6e1077d40a8083ce3c0d756a564866",include_str!("S07S/daylight.metal")),
        (3,"S07") => ("559f809c827ace2889a9b3c12f32e6019e130edd6bdb50185b55bfeb6d72ed8f",include_str!("S07/clear_dusk.metal")),
        (3,"S07P") => ("36222a1bfef5d99aff3d18246786032a148893669c41d975b251928a119c81fa",include_str!("S07P/clear_dusk.metal")),
        (3,"S07S") => ("a46527f6433cb203edf7fc1e48be3b4648f8e2e6b95f70980de103b27446a1bc",include_str!("S07S/clear_dusk.metal")),
        _ => ("",""),
    }
}
