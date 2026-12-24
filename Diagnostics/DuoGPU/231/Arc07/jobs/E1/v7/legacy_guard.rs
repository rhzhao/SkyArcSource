#![allow(dead_code)]
mod nora { pub const PHOTOS:[usize;5]=[150,264,429,504,549]; }
include!("../samples/v6/guard_generated.rs");
include!("bypass_guard.rs");
#[test]
fn reproduces_v6_parser_fallthrough() {
    for arg in forbidden() {
        let a=arg.split_ascii_whitespace().map(str::to_owned).collect::<Vec<_>>();
        assert_eq!(Capture232::parse(&a), Ok(None), "{arg}");
        println!("v6 accepted {arg}");
    }
}
