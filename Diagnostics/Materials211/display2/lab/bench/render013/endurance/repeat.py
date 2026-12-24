"""Mac controls: isolate whether an identical second call depends on target storage or shader warm-up."""
import os
from pathlib import Path
root=Path(os.environ['E'])/'macProbe/graphics/src/apple'
p=root/'review.rs'
src=p.read_text()
def sub(a,b):
    global src
    assert src.count(a)==1,a
    src=src.replace(a,b)
sub('for (slot,arm) in b"AAA".iter().enumerate(){','''for (slot,arm) in b"AAAA".iter().enumerate(){''')
sub('scene.urban_arm=*arm;', '''scene.urban_arm=if slot==0 {std::env::var("BEFORE").unwrap_or("A".to_string()).as_bytes()[0]} else {*arm};
                        let alt=std::env::var_os("COLD_TARGETS").map(|_|Targets::new(&d,[1536,1081]).unwrap());
                        let t=alt.as_ref().unwrap_or(&t);
                        let no=std::env::var_os("BEFORE_NO_CITY").is_some()&&slot==0;
                        if no{std::env::set_var("NO_CITY","1");}''')
sub('let read=SampledFrame::take(&d,cmd,&t,&sub,id as u32,k);','''if no{std::env::remove_var("NO_CITY");}
                        let read=SampledFrame::take(&d,cmd,&t,&sub,id as u32,k);''')
p.write_text(src)
