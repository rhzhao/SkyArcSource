"""Standalone declaration checking with existing Rust library metadata only. No linking or execution of Metal."""
from common import *
from patch import gen
import subprocess
def snippets():
    old,new,get=gen()
    g=new['geometry.rs'];v=new['review.rs'];s=new['scene.rs']
    def part(ss,a,b):
        assert ss.count(a)==1,a
        i=ss.index(a);j=ss.index(b,i)
        return ss[i:j]
    return {
        'GETTER':get,
        'WIDTH':part(g,'    pub(super) fn main_index_bytes219(','    pub(super) fn generation219('),
        'DRAW':part(g,'    pub fn draw(&self, enc:','    pub(super) fn has_trees('),
        'ENCODER':s[s.index('// Entire file is confined'):],
        'GUARD':part(v,'    let mode=env::var("SKYARC_LAB_GATE")','    let mut enc=std::io::BufWriter'),
        'DECL':part(v,'            let mut job: Option<super::scene::D3Index231>', '            for rep in 0..(warm+reps)'),
        'STAGE':part(v,'                    if relocate && rep >= warm {\n                        let page', '                    let begin=Instant::now();'),
        'DONE':part(v,'                    let mut state=super::scene::retire231();','                    if state.profile!=0'),
    }
def fill(template,fields):
    for k,v in fields.items():
        key='@@'+k+'@@'
        assert template.count(key)==1,key
        template=template.replace(key,v)
    assert '@@' not in template
    return template
def run():
    code=fill((J/'contract.rs.in').read_text(),snippets())
    save('contract.rs',code)
    base=DEP
    dep=next(base.glob('metal/*/out/libmetal-*.rlib'))
    args=[T/'rustc','--crate-name','checkd3','--edition=2021','--cfg','test','--crate-type','lib','--emit=metadata','--extern','metal='+str(dep),'-o','-','contract.rs']
    for x in sorted(base.glob('*/*/out')):
        if x.is_dir(): args+=['-L','dependency='+str(x)]
    data=subprocess.run(args,cwd=J,stdout=subprocess.PIPE)
    assert data.returncode==0 and data.stdout
    print('Rust type check with existing Metal declarations. CPU only. No program linked or run.')
    listed([J/'contract.rs.in',J/'contract.py',J/'contract.rs',J/'D3RELOC.patch',dep,T/'rustc'],'contract_inputs.sha256')
if __name__=='__main__':run()
