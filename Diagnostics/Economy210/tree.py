from pathlib import Path
import os
D=Path(os.environ['D'])
p=D/'bench210/graphics'
(p/'shaders/scene.wgsl').write_bytes((Path(os.environ['S'])/'src210/graphics/shaders/scene.wgsl').read_bytes())
s=(p/'src/apple/scene.rs').read_text()
def sub(a,b):
 global s
 assert s.count(a)==1
 s=s.replace(a,b)
sub('if self.eco_off {u.atmosphere[3]=0.;}', 'let skip_leaf=self.eco_off;')
sub('if direct && quality >= 0 {','''if direct && quality >= 0 && skip_leaf {
            self.leaves=None;
            let e=pass("Neutral leaf", None, Some(&self.foliage));
            e.end_encoding();
        }
        if direct && quality >= 0 && !skip_leaf {''')
(p/'src/apple/scene.rs').write_text(s)
s=(p/'src/apple/review.rs').read_text()
s=s.replace("let moving=mode==\"move\";",'let moving=true;').replace('let photo=mode=="photo";','let photo=false;')
s=s[:s.index('        let order:&[&str]')] + '''
        let order=&["BPRM","MRPB","PMBR","RBMP"];
        for id in [1usize,6,7,8,9,10,11,15,17,20,21,22,23,24,25,27] {
''' + s[s.index('            let i=(id-1)%14;'):]
s=s.replace('let snap=photo && k>=0;', 'let snap=rep==0 && (k==24 || (k>=0 && (id==9 || id==23)));').replace('if photo {fs::create_dir_all(&path).unwrap();}', 'fs::create_dir_all(&path).unwrap();').replace('2*rep as u32+k as u32','k as u32')
(p/'src/apple/review.rs').write_text(s)
