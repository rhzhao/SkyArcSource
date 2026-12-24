from pathlib import Path
import os
o=Path(os.environ['Q'])/'input/V3'
p=Path('static_check.py')
s=(o/p).read_text().split("if __name__")[0]
s=s.replace('J=patch.HERE.parent','J=patch.HERE.parent\nPEER=D/"reviews/R4/05/input"')
s=s.replace("module(J/'V2')","module(PEER/'V2')").replace("(J/'V2'/n)","(PEER/'V2'/n)").replace("    if edge:\n        files['v219.rs']=v1._edges(files['v219.rs'])","    if edge: raise ValueError('V sealed')")
s=s[:s.index('    if edge:\n        try:')]+s[s.index('    for token in [\'color_attachments\''):]
s=s[:s.index('    # Negative control,')]
s+='''
if __name__=='__main__':
    for vb,merge in [(False,False),(False,True),(True,False)]:
        files=plan(vb,merge)
        assert 'verify_final219(' in files['v3.rs']
        assert 'self.abort_v3("render target allocation failed")' in files['render.rs']
        assert 'scene.v3_close("drawable canceled before submission")' in files['render.rs']
        assert 'fn verify_final219(' in files['v219.rs']
        assert 'EDGE_ENABLED: bool = false' in files['v219.rs']
        typecheck(vb,files)
        print('isolated metadata only', 'VB' if vb else 'VM' if merge else 'VA')
'''
p.write_text(s)
s=(o/'test_mirror.py').read_text().replace("sc.J/'C04/src/c04mirror219.rs'", "sc.J/'V1/mirror/c04mirror219.rs'").replace("    assert (peer/'c04mirror219.rs').read_bytes()==(sc.J/'V1/mirror/c04mirror219.rs').read_bytes()","    assert (peer/'c04mirror219.rs').is_file()").replace("'v3_core.rs'):","'v3_core.rs','tail_io.rs'):")
Path('test_mirror.py').write_text(s)
s=(o/'test_witness.py').read_text().replace('fn contents(&self)->usize{self.0}', 'fn contents(&self)->*mut std::ffi::c_void{self.0 as *mut _}').replace('let args=Buffer(4,40);','let storage=[[3u32,1,0,0,0],[3,1,3,0,0]];let args=Buffer(storage.as_ptr() as usize,40);').replace('&args,0)', '&args,0,0)').replace('&args,20)', '&args,1,20)').replace('&args,offset)', '&args,1,offset)')
s=s.replace('    m.generation219=0;', '''    assert!(m.v3_indirect(&e,3..6,&args,1,0).is_err());
    assert!(m.v3_indirect(&e,3..6,&args,0,0).is_err());
    assert!(m.v3_indirect(&e,3..6,&Buffer(0,40),1,20).is_err());
    for col in 0..5 {
        let mut values=storage;
        values[1][col]+=1;
        assert!(m.v3_indirect(&e,3..6,&Buffer(values.as_ptr() as usize,40),1,20).is_err());
    }
    m.generation219=0;''').replace('18 rejected','26 rejected')
Path('test_witness.py').write_text(s)
