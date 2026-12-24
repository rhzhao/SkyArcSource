import os,pathlib
D=pathlib.Path(os.environ['D'])
p=D/'bench210/graphics/src/apple'
base=pathlib.Path(os.environ['S'])/'src210/graphics/src/apple'
s=(base/'scene.rs').read_text()
def append(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a))
 s=s.replace(a,a+'\n'+b)
append('pub(super) full_mirror: bool,','    pub(super) eco_off: bool, pub(super) eco_mask: u8,')
append('full_mirror: false,','            eco_off:false,eco_mask:0,')
append('let clear = self.clear_dusk.is_some() && use_clear_dusk(specialized, time, &u);','        self.eco_mask=8*(specialized as u8)+16*(clear as u8); if self.eco_off {u.atmosphere[3]=0.;}')
append('if hardware.is_none() && direct && self.cell != Some(cell) {','            self.eco_mask|=1;')
append('if self.leaves.as_ref() != Some(&key) {','                self.eco_mask|=2;')
append('if u.atmosphere[3] > 0. && sea.peek().is_some() {','            self.eco_mask|=4;')
(p/'scene.rs').write_text(s)
(p/'review.rs').write_text((base/'review.rs').read_text()+(D/'measure.rs').read_text())
