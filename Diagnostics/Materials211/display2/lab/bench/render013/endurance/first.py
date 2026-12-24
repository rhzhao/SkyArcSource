"""Repeat the first frame with paired, frozen host-only controls."""
from pathlib import Path
import os
tree=Path(os.environ['E'])/'macProbe/graphics/src/apple'
p=tree/'review.rs'
src=p.read_text()
assert src.count('for id in [48usize,49,50,53,54]')==1
src=src.replace('for id in [48usize,49,50,53,54]','for id in [48usize]').replace('for k in 0..7 {','for k in 0..1 {').replace('b"AABFTLMRA"','b"AAA"')
p.write_text(src)
p=tree/'scene.rs'
src=p.read_text()
def edit(a,b):
    global src
    assert src.count(a)==1,a
    src=src.replace(a,b)
edit('        self.settle_at = self.stream.pending()', '''        if std::env::var_os("REPLAN").is_some(){self.stream.advance(d,&self.land.tiles,focus,drift,true);}
        let mut aa:Vec<_>=self.stream.active.keys().copied().collect();
        aa.sort();eprintln!("ids {:?}",aa);
        self.settle_at = self.stream.pending()''')
edit('let traffic = if map {','let traffic = if map || std::env::var_os("NO_CARS").is_some() {')
edit('        if let Some(b) = &self.beacons {','        if let Some(b) = self.beacons.as_ref().filter(|_|std::env::var_os("NO_BEACONS").is_none()) {')
edit('if let Some((batch, n)) = traffic.filter(|_| night) {','if let Some((batch, n)) = traffic.filter(|_| night && std::env::var_os("NO_LIGHTS").is_none()) {')
edit('        let clip = planes(v.vp);','''        eprintln!("globals {:?}",u);
        let clip = planes(v.vp);''')
p.write_text(src)
