"""Standalone CPU check of the emitted metadata writer, independent of a renderer or app."""
from cpu232 import *
import zlib

def run(out):
    dest=out/'save-cpu'
    dest.mkdir()
    trial=(out/'trial.rs').read_text()
    method=extract(trial,'    fn save(&self, path: &std::path::Path, interrupted:', '\n}\n\nimpl Trial {')
    source='''
mod lab218 {pub(super) fn meta_json()->String {"{}".into()}}
mod replay {
    use std::{fs,io::{self,Write}};
    mod nora {pub const PHOTOS:[usize;5]=[150,264,429,504,549];}
    fn memory219()->(u64,u64){(1,2)}
    mod sha232 {include!("@SHA@");}
    struct Probe219{meta:serde_json::Value,submissions:Vec<u32>}
    impl Probe219{
        fn handoff(&self,_:&std::path::Path)->Option<serde_json::Value>{None}
@METHOD@
    }
    pub(super) fn run(name:&str,profile:Option<&str>,partial:bool){
        let mut meta=serde_json::json!({"run":name,"synthetic":true,"recovery":false,"mode":"nora"});
        if let Some(p)=profile {meta["mode"]="nora-photos".into();meta["capture232"]=p.into();}
        let probe=Probe219{meta,submissions:vec![0;690]};
        let root=std::path::Path::new(name);
        if partial {assert!(probe.save(root,false).is_err());}
        else {probe.save(root,false).unwrap();}
    }
}
fn main() {
    replay::run("synthetic-two60",Some("two60"),false);
    replay::run("synthetic-fixed",Some("fixed"),false);
    replay::run("synthetic-timing",None,false);
    replay::run("synthetic-partial",Some("two60"),true);
}
'''.replace('@SHA@',str(HERE/'sha232.rs')).replace('@METHOD@',method)
    (dest/'source.rs').write_text(source)
    cmd=[TOOLS/'rustc','--edition=2021','-C','opt-level=2','-C','embed-bitcode=yes','-C','lto=thin',
         dest/'source.rs','-o',dest/'check',
         '--extern','serde_json='+str(lib('serde_json','a8f4f6344832b90c')),
         '--extern','flate2='+str(lib('flate2','21e91b89807056fe'))]
    for path in sorted(DEPS.glob('*/*/out')):
        if path.parent.parent.name.startswith('sky'):continue
        cmd+=['-L','dependency='+str(path)]
    subprocess.run(cmd,check=True)
    baseline=['flight.csv','nora.csv','route218.csv']
    images=[f'Nora-{i:02}.png' for i in range(1,6)]+['capture232.jsonl']
    motion=[f'Motion/frame-{i:04}.png' for i in [*range(228,288),*range(459,519)]]
    targets={'synthetic-two60':baseline+images+motion,'synthetic-fixed':baseline+images,'synthetic-timing':baseline,
             'synthetic-partial':baseline+images+motion[:-1]}
    for label,names in targets.items():
        root=dest/label
        root.mkdir()
        for key in names:
            path=root/key
            path.parent.mkdir(exist_ok=True)
            with path.open('xb') as f:
                f.write(('CPU TEST PLACEHOLDER '+key+'\n').encode())
                if label=='synthetic-two60' and key=='capture232.jsonl':
                    f.seek(128*1024*1024-1)
                    f.write(b'\n')
    proc=subprocess.run([dest/'check'],cwd=dest,text=True,capture_output=True,check=True)
    log=proc.stderr.splitlines()
    assert len(log)==2
    (dest/'stderr.log').write_text(proc.stderr)
    stats={}
    for label,names in targets.items():
        root=dest/label
        marker=root/'nora219.json'
        assert not (root/'nora219.json.part').exists()
        if label=='synthetic-partial':
            assert not marker.exists()
            stats[label]=dict(missing_last_file_rejected=True)
            continue
        app=json.loads(marker.read_text())
        assert set(app['files_crc32'])==set(names)
        time_only=label=='synthetic-timing'
        assert ('files_sha256' not in app)==time_only
        if not time_only:
            assert set(app['files_sha256'])==set(names)
            assert f'Duo232 manifest run={label} sha256={digest(marker)}' in log
        for key in names:
            check=0
            sig=hashlib.sha256()
            with (root/key).open('rb') as f:
                while blob:=f.read(65536):
                    check=zlib.crc32(blob,check);sig.update(blob)
            assert app['files_crc32'][key]==f'{check:08x}'
            if not time_only:assert app['files_sha256'][key]==sig.hexdigest()
        stats[label]=dict(crc=len(names),sha256=0 if time_only else len(names),max_bytes=max((root/k).stat().st_size for k in names))
    (dest/'summary.json').write_text(json.dumps(stats,indent=2))
    print('Emitted writer with mock lab and empty placeholder payloads',stats,flush=True)

if __name__=='__main__':
    assert sys.argv[1].isalnum()
    run(HERE/'samples'/sys.argv[1])
