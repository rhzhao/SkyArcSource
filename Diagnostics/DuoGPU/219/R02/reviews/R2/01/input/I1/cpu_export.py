"""Run only the platform-independent serializer against labelled, synthetic inputs."""
from pathlib import Path
import os
import json
import slope
import patch
import runpy
import subprocess
import tempfile
from selfcheck import HERE,RUST,BIN

def run(tmp):
    # Use existing, pinned host serde artifacts. Do not build dependencies or the client.
    cache=RUST/'target/native-4d6b912c4c5cc2465d70/release/build'
    cmd=[BIN/'rustc','--edition','2021','--test',HERE/'cpu_export.rs','-o',tmp/'cpu-export']
    for name in ['serde','serde_core','serde_json','serde_derive','itoa','memchr','zmij']:
        for output in (cache/name).glob('*/out'):
            cmd+=['-L','dependency='+str(output)]
            if name in ('serde','serde_json'):
                items=list(output.glob('lib'+name+'-*.rlib'))
                if len(items)==1:
                    cmd+=['--extern',name+'='+str(items[0])]
    body=(HERE/'meter/report.rs').read_text()
    (tmp/'report_body.rs').write_text(body.replace('//!','//',1))
    menu=(HERE/'meter.rs').read_text()
    body=menu[menu.index("use super::{trial"):].replace("use block2::RcBlock;","").replace("use objc::{msg_send, runtime::Object, sel, sel_impl};","")
    body=body[:body.index("    pub(super) fn attach(")]+"}\n"+body[body.index("impl Drop for Notice"):]
    body=body.replace('include!("meter/sha.in")', "crate::SHAS")
    (tmp/'menu_body.rs').write_text(body)
    worker=(HERE/'meter/worker.rs').read_text()
    (tmp/'ledger_body.rs').write_text(worker[worker.index("#[derive(Default)]\nstruct Ledger"):worker.index("fn command(")])
    (tmp/'gate_body.rs').write_text(worker[worker.index("#[derive(Default)]\nstruct Life"):worker.index("    fn submit(")]+"}\n")
    button=patch.EDITS['ui.rs'][2][1]
    (tmp/'home_button.rs').write_text("{"+button[button.index("c.button("):button.index("// Top-right status.")]+"}")
    env=dict(os.environ,HOME=str(tmp),TMPDIR=str(tmp),I1_MODULE=str(tmp),CARGO_PKG_VERSION='CPU-FIXTURE',
             CLANG_MODULE_CACHE_PATH=str(tmp/'clang'))
    subprocess.run(cmd,env=env,check=True)
    subprocess.run([tmp/'cpu-export','--test-threads','1'],env=env,check=True)
    validate=runpy.run_path(str(HERE.parent/'I2/duo-meter-export.py'))['validate']
    handoff=runpy.run_path(str(HERE.parent/'I2/duo-nora.py'))['check_handoff']
    for mode in ('quick','full','cancel','fail'):
        label='CPU-FIXTURE-'+mode
        result=validate(tmp/'Documents/SkyTrials'/label,label,220,mode)
        if not result['expected']:
            raise ValueError('I2 rejected '+label)
        root=tmp/'Documents/SkyTrials'/label
        device=json.loads((root/'device.json').read_text())
        checks=json.loads((root/'checks.json').read_text())
        link=dict(checks,live=checks['resources']['live'],app_libraries=device['app_libraries'])
        app=dict(meter_handoff=link,run=label+'-nora',build=device['build'],lab=device['app_libraries'])
        meta=dict(arm='A',mode='nora')
        handoff(meta,app)
        link['seal_after']='stale'
        try:
            handoff(meta,app)
        except ValueError:
            pass
        else:
            raise ValueError("stale handoff accepted")
        diagnosis=slope.load(root)
        if len(diagnosis['slopes']) != (8 if mode=='full' else 0):
            raise ValueError("missing memory slope")
        if diagnosis['observed_drift'] or diagnosis['incomplete'] != (mode in ('cancel','fail')):
            raise ValueError("wrong synthetic drift")
        if mode=='full':
            checks['samples'].pop()
            try:
                slope.analyse(checks,device,{})
            except ValueError:
                pass
            else:
                raise ValueError("incomplete passing bracket accepted")
        print('I2.validate + handoff + stale rejection + slope OK',label,result['status'],'synthetic only')
if __name__=='__main__':
    out=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='CPU-FIXTURE-'))
    print('CPU-only synthetic export root',out)
    run(out)
