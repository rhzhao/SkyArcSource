"""Second Mac-only pass. Keep the exact shaders baked into 189 separate."""
from pathlib import Path
import os
p=Path(os.environ["X"])/"src189"/"graphics/src/apple"
def edit(path,edits):
    path=p/path
    s=path.read_text()
    for before,after,n in edits:
        assert s.count(before)==n,(before,s.count(before))
        s=s.replace(before,after)
    path.write_text(s)

# Use original vertex + original fragment libraries outside the terrain.
# Bind the two real period inputs independently and only on two FS.
edit("review.rs",[
    ("assert!(candidate.is_ascii_uppercase());",'assert!(candidate.is_ascii_uppercase() || "12345".contains(candidate));',1),
    ('"DFPUN".contains','"DFPUN145".contains',2),
])
edit("pipeline.rs",[
    ("make_period(d,lib,vs,fs,alpha,false)","make_period(d,lib,vs,fs,alpha,false,None,0)",1),
    ("alpha: bool, day_dusk:bool)", "alpha: bool, day_dusk:bool, land: Option<&LibraryRef>, selector: u8)",1),
    ("p.set_fragment_function(Some(&*lib.get_function(fs, values())?));","""let fun = if let Some(special) = land.filter(|_| (selector!=5 && fs=="terrain_fs") || (selector!=4 && fs=="ridge_fs")) {
            let v = FunctionConstantValues::new();
            let night: u8 = 0;
            let flags: u32 = 0;
            v.set_constant_value_at_index((&night as *const u8).cast(),MTLDataType::Bool,0);
            v.set_constant_value_at_index((&flags as *const u32).cast(),MTLDataType::UInt,1);
            special.get_function(fs,Some(v))?
        } else {lib.get_function(fs, values())?};
        p.set_fragment_function(Some(&fun));""",1),
    ("let shader = d.new_library_with_source(src, &opt)?;","""let focused = src.contains("flags_019");
        let select_019=if src.starts_with("// focus_4"){4}else if src.starts_with("// focus_5"){5}else{1};\n        let land = focused.then(|| d.new_library_with_source(src,&opt)).transpose()?;
        let shader = d.new_library_with_source(if focused {include_str!(concat!(env!("OUT_DIR"),"/hardware.metal"))} else {src}, &opt)?;""",1),
    ('src.contains("skyarc_other_period"))','src.contains("skyarc_other_period"), land.as_deref(), select_019)',2),
])
