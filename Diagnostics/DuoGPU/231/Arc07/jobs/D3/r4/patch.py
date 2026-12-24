"""Build the isolated test diff in memory, no changes to labcut."""
from common import *
import difflib,subprocess
HEADER='serial,rep,arm,page,draw0,first_index,end_index,index_count,index_bytes,copy,vb_offset,ib_offset,staged_bytes,ib_crc32,rear_crc32,scratch_crc32,vb_crc32'
def once(s,k,v):
    assert s.count(k)==1,k
    return s.replace(k,v,1)
def header():
    return (J/'index.rs.in').read_text().replace('@@BODYCRC@@','1680489433').replace('@@ROTCRC@@','3502568216')
def expected():
    return [[490,r,k,7,8,FIRST,END,END-FIRST,4,int(k!='O'),0,0 if k=='Z' else OFFSET,N,IV,1680489433,
        3502568216 if k=='Z' else IV,VC] for r,k in enumerate(ARMS,1)]
def gen():
    old={s:(A/s).read_text() for s in PIN}
    assert all(sha(v.encode())==PIN[k] for k,v in old.items())
    g=old['geometry.rs']
    key='    pub(super) fn main_index_bytes219(&self) -> u32 {'
    getter='''    #[cfg(all(test, target_os="macos"))]
    pub(super) fn d3_main231(&self) -> &Buffer {
        assert!(self.facade && self.len == 1497126 && self.index_type == MTLIndexType::UInt32);
        assert!(self.witness219.is_none() && self.cuts219.is_none() && self.generation219 == 0);
        &self.i
    }

'''
    g=once(g,key,getter+key)
    s=old['scene.rs']
    s=once(s,'pub(super) struct Lab231 {','pub(super) struct Lab231 {\n    pub index231: Option<D3Index231>,')
    s=once(s,'pub(super) fn arm231(mode:&str,capture:bool) {','''pub(super) fn arm231(mode:&str,capture:bool,index231:Option<D3Index231>) {
    assert!(index231.is_none() || (mode == "D3CUT" && capture));''')
    s=once(s,'Some(Lab231{mode:mode.to_string(),','Some(Lab231{index231,mode:mode.to_string(),')
    s=once(s,'                m.draw(e,ix.clone());','''                if d3cut && page == 7 && ix.start == 379401 && r.index231.is_some() {
                    assert!(r.capture && !alt);
                    let ordinal = r.trace.len();
                    r.index231.as_mut().unwrap().issue(m,e,&ix,ordinal);
                } else {
                    m.draw(e,ix.clone());
                }''')+header()
    v=old['review.rs']
    key='    if mode == "D3CUT" {\n        assert!(pts == [490] && period == 0 && warm == 1 && reps == 1 && capture);'
    guard='''    let relocate = match env::var_os("SKYARC_D3_RELOC") {
        None => false,
        Some(key) => {
            assert!(key == "1" && mode == "D3CUT");
            assert!(env::var("SKYARC_MOBILE_BUDGET").as_deref() == Ok("1"));
            true
        }
    };
    if mode == "D3CUT" {
        assert!(pts == [490] && period == 0 && warm == 1 && reps == (if relocate {6} else {1}) && capture);'''
    v=once(v,key,guard)
    key='    let mut enc=std::io::BufWriter::new(fs::File::create(dir.join("draws.csv")).unwrap());'
    v=once(v,key,'''    let mut bindings = relocate.then(|| {
        let mut f = fs::File::create_new(dir.join("d3binding.csv")).unwrap();
        writeln!(f,"@@HEADER@@").unwrap();
        f
    });
'''.replace('@@HEADER@@',HEADER)+key)
    key='            for rep in 0..(warm+reps) {'
    v=once(v,key,'''            let mut job: Option<super::scene::D3Index231> = None;
'''+key)
    key='                    super::scene::arm231(&mode,capture && rep>=warm);'
    v=once(v,key,'''                    if relocate && rep >= warm {
                        let page = &s.v3_city()[7];
                        if rep == warm { job = Some(super::scene::D3Index231::new(&d, page)); }
                        job.as_mut().unwrap().stage(page, rep);
                    }
                    super::scene::arm231(&mode,capture && rep>=warm,job.take());''')
    key='                    let state=super::scene::retire231();'
    v=once(v,key,'''                    let mut state=super::scene::retire231();
                    if relocate && rep >= warm {
                        assert!(state.trace.len()==22 && state.pages==22 && state.uses==0 && state.switches==0);
                        assert!(s.planar_encoded && s.uploaded() == (0,0));
                        let mut done = state.index231.take().unwrap();
                        done.finish(&s.v3_city()[7], rep, bindings.as_mut().unwrap());
                        job = Some(done);
                    } else {
                        assert!(state.index231.is_none());
                    }''')
    return old,{'geometry.rs':g,'scene.rs':s,'review.rs':v},getter
def save_patch():
    files=[*check_inputs(),J/'common.py',J/'patch.py',J/'index.rs.in',J/'bytes.csv',R/'D3CUT.csv',T/'rustfmt']
    old,new,getter=gen()
    for n in ('buffer.rs','encoder.rs','resource.rs','lib.rs'):files.append(MTL/n)
    for n in ('MTLBuffer.h','MTLRenderCommandEncoder.h'):files.append(SDK/n)
    assert 'newBufferWithLength:bytes options:MTLResourceOptions::StorageModeShared.bits()' in old['render.rs']
    assert 'newBufferWithBytes:bytes.as_ptr() length:bytes.len() options:MTLResourceOptions::StorageModeShared.bits()' in old['render.rs']
    assert 'indexBufferOffset must be a multiple of the index size' in (SDK/'MTLRenderCommandEncoder.h').read_text()
    assert 'fn draw_indexed_primitives(' in (MTL/'encoder.rs').read_text()
    assert 'fn storage_mode(&self) -> MTLStorageMode' in (MTL/'resource.rs').read_text()
    assert len(old['scene.rs'].split('// Entire file is confined'))==2
    assert old['scene.rs'].split('// Entire file is confined')[0]==new['scene.rs'].split('// Entire file is confined')[0]
    assert old['geometry.rs']==new['geometry.rs'].replace(getter,'')
    assert new['review.rs'].index('let mut state=super::scene::retire231();')>new['review.rs'].rindex('cmd.wait_until_completed()')
    assert new['review.rs'].index('done.finish(')>new['review.rs'].rindex('cmd.wait_until_completed()')
    for name,body in new.items():
        subprocess.run([T/'rustfmt','--edition','2021','--config','skip_children=true','--emit','stdout'],input=body,
            text=True,cwd=J,stdout=subprocess.DEVNULL,check=True)
    p=''
    for name,body in new.items():
        rel='graphics/src/apple/'+name
        p+=''.join(difflib.unified_diff(old[name].splitlines(True),body.splitlines(True),'a/'+rel,'b/'+rel))
    save('D3RELOC.patch',p)
    for tag,sources in [('source',old),('applied',{**old,**new})]:
        save(tag+'.sha256',''.join(sha(body.encode())+'  graphics/src/apple/'+name+'\n' for name,body in sorted(sources.items())))
    table('expected_binding.csv',HEADER,expected())
    logical=[[490,rep,*[r[k] for k in ('page','first_index','end_index','index_bytes')],0] for rep in range(1,7) for r in rows(R/'D3CUT.csv')]
    table('expected_draws.csv','serial,rep,page,first_index,end_index,index_bytes,alternate',logical)
    assert len(logical)==132
    subprocess.run(['git','-C',str(L),'apply','--check',str(J/'D3RELOC.patch')],env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'),check=True)
    listed(files,'patch_inputs.sha256')
    print('Clean application and Rust syntax ok. Original scene outside the test block, geometry upload and draws, PSO and shader untouched.')
    print('Patch',sha(p.encode()),'logical facade submissions',len(logical),'staged',len(expected())*N)
    print((J/'expected_binding.csv').read_text())
if __name__=='__main__':save_patch()
