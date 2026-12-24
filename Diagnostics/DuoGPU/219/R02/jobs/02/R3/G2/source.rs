//! Accepted source pairs from parent.json, indexed by actual library ID.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Source {
    library: u8,
    gc3: bool,
}

impl Source {
    pub fn new(library: u8, sha: &str) -> Option<Self> {
        let gc3 = match (library, sha) {
            (1, "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9") => false,
            (1, "a10261f0bc28db1e7a6068cfac25a2e2ac3c981ac38b27cd68a0d736098dd883") => true,
            (2, "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d") => false,
            (2, "6f4c93ea8faffe303d2089c6789fd7593c2447efbad213bf1d77d807b60626cf") => true,
            (3, "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877") => false,
            (3, "b0920fa351ab64b6ad295a6398da767f5b8d16a3c7f474544f28ecb3947c90f9") => true,
            (4, "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896") => false,
            (4, "f3239ffd9062e05b909e5a15aa56890ff3bdee80a097e04c7874e369af056b5d") => true,
            (5, "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6") => false,
            (5, "2f36b9224f481a8589a4340ed2166d969a4685dead7a98a78baa20776fc12b6b") => true,
            _ => return None,
        };
        Some(Self { library, gc3 })
    }
}
