pub(super) fn xresolve231(kind:&str,want:Option<&str>)->Result<&'static str,String>{
    match (kind,want) {
        ("D",Some("r1"))=>Ok("r1"),
        ("D",Some("r2"))=>Ok("r2"),
        ("D"|"N",Some("base"))=>Ok("base"),
        ("F"|"B"|"C",Some("base"))=>Ok("none"),
        _=>Err(format!("SKYARC_X_RESOLVE refused: kind={kind} value={want:?}")),
    }
}
