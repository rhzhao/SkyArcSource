"""Private Mac display sample. Only changes a clone under Diagnostics."""
from run import D,digest
import sys,os,subprocess,fcntl,json,time
from pathlib import Path
root=D/'display3'
lab=root/'lab'
def patch(file,a,b):
    path=lab/'graphics/src/apple'/file
    t=path.read_text()
    assert t.count(a)==1, (file,a[:50])
    path.write_text(t.replace(a,b))
def setup():
    root.mkdir()
    subprocess.run(['cp','-cR',D/'frozen',lab],check=True)
    import importlib.util
    spec=importlib.util.spec_from_file_location('sea',Path(__file__).resolve().parent/'SEA/patch.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.apply(lab)
    patch('pipeline.rs','        Self::compile(d, rt, src)','''        if rt {
            let arm=std::env::var("DISPLAY211").unwrap();
            assert!(matches!(arm.as_str(),"AA"|"M03stable"));
            let code=std::fs::read_to_string(format!("/Volumes/SkyArcStorage/Diagnostics/Materials211/proof/{arm}/hardware.metal")).unwrap();
            if arm=="AA" {assert_eq!(code,src);}
            eprintln!("Mac display material {arm} SEA={}",std::env::var("SKYARC_SEA_PROOF").unwrap());
            return Self::compile(d,true,&code)
        }
        Self::compile(d, rt, src)''')
    patch('trial.rs','        if order.is_empty() {','''        if let Ok(ids)=std::env::var("IDS211") {
            let ids=ids.split(',').map(|x|x.parse::<usize>().unwrap()).collect::<Vec<_>>();
            order.retain(|x|ids.contains(&(x+1)));
        }
        if order.is_empty() {''')
    # A CLI-launched Mac window may be visible without being key. Only
    # keep its scripted replay advancing while visible. Occlusion and the
    # interruption flag remain active. No focus, cadence or drawable hacks.
    patch('mod.rs','(self.active || self.tour.is_some())','(self.active || self.tour.is_some() || self.trial.is_some())')
    patch('host.rs','self.hidden = hidden;', 'eprintln!("Mac occluded={hidden}"); self.hidden = hidden;')
    patch('host.rs','self.focused = on;', 'eprintln!("Mac focused={on}"); self.focused = on;')
    patch('mod.rs','                    self.trial = None;\n                    self.action(Action::Home);','''                    self.trial=None;
                    self.gpu.drain();
                    std::process::exit(0);''')
    patch('host.rs','.with_title("SkyArc Apple")\n        .with_inner_size(LogicalSize::new(1280., 800.))','.with_title("SkyArc 211 · Mac GPU test")\n        .with_inner_size(LogicalSize::new(1024., 720.))')
    subprocess.run(['bash','-c','. tools/rust-env.sh && cargo build -p sky-arc --bin sky-apple --release --no-default-features --features apple-native --offline --locked'],env=dict(os.environ,CARGO_TARGET_DIR=str(D/'target')),cwd=lab,check=True)
    subprocess.run(['cp','-c',D/'target/release/sky-apple',root/'mac211'],check=True)
def go(label,arm,sea,ids):
    assert arm in ['AA','M03stable'] and sea in ['0','1']
    p=root/label
    p.mkdir()
    env={k:v for k,v in os.environ.items() if not k.startswith(('SKYARC_','M211_'))}
    env.update(HOME=str(p),DISPLAY211=arm,SKYARC_SEA_PROOF=sea,IDS211=ids)
    exe=root/'mac211'
    manifest=dict(shader=arm,sea=sea,ids=ids,sha=digest(D/'proof'/arm/'hardware.metal'),bin=digest(exe))
    (p/'inputs.json').write_text(json.dumps(manifest))
    print('start',label,arm,sea,ids,flush=True)
    with (p/'log').open('w') as f:
        subprocess.run([exe,'--duo','timing','--run',label,'--quality','2'],cwd=lab,env=env,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=35+14*len(ids.split(',')))
    log=(p/'log').read_text()
    assert 'Duo done rows=' in log and f'Mac display material {arm} SEA={sea}' in log
    assert (p/f'Documents/SkyTrials/{label}/flight.csv').is_file()
    print('done',label,flush=True)
if __name__=='__main__':
    if sys.argv[1]=='build':setup()
    else:
        with (D/'serial.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            for spec in sys.argv[1:]:go(*spec.split(':'))
