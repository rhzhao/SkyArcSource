"""Read-only release validation, or first-time creation of two file lists in this private folder."""
from pathlib import Path
import hashlib,json,sys
from evidence232 import HERE,rows

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):
    return json.loads(path.read_text())

CORE=['assemble232.py','collect232.py','compare232.py','chronology232.py','validate232.py',
      'guard232.rs','observe232.rs','sha232.rs','parent232.inc','references232.inc','base232.inc']
FROZEN=['trial.rs','scene.rs','render.rs','duo-nora.py']
SUMMARY=['assembly.json','capture232.diff','delta-v6-v7.diff','patchcheck.json','cpu-summary.json',
         'camera_cpu.jsonl','traffic_cpu.jsonl','base_cpu.jsonl','traffic-summary.json','basecheck.json',
         'archive221-observations.json','legacy221-motion.json','legacy230-positive.json','archived229-negative.json',
         'historical-controls.json','preflight-controls.json','day-comparison.json','dusk-comparison.json',
         'one-pixel-F.json','one-pixel-FN.json','save-cpu/summary.json','negative/summary.json',
         'negative/v7/summary.json','negative/v7/results.jsonl','ledger/summary.json','ledger/pair.json',
         'real-uniforms/observer_typecheck.txt','SYNTHETIC-ONLY-BUNDLE.json']
def check_list(path,files,create):
    lines=''.join(f'{sha(p)}  {p.relative_to(HERE)}\n' for p in sorted(set(files)))
    if create:
        with path.open('x') as f:f.write(lines)
    assert path.read_text()==lines
    print(path.name,len(lines.splitlines()),sha(path),flush=True)

def main(create):
    assert Path.cwd().samefile(HERE)
    assert sha(HERE.parent/'handoff.sha256')=='c8018d8163632193f1216cd3f446a85698c7b543e962334c657778a42e1571bb'
    out=HERE/'samples/v7';repeat=HERE/'samples/verify7'
    assert len(read(HERE/'repro-neon/v6-neon.json'))==11
    assert all(x.get('accepted',True) for x in read(HERE/'repro/observations.json').values())
    counts=[]
    for root in [HERE/'repro',HERE/'repro-neon',out,repeat]:
        index=(root/'evidence.jsonl').read_text()
        assert index==''.join(rows(root))
        counts.append(len(index.splitlines()))
    print('verified evidence entries',counts,flush=True)
    assert counts==[2491,984,13342,13341]
    for key in FROZEN+SUMMARY:
        assert sha(out/key)==sha(repeat/key),key
    for relative in ('negative.log','negative/rejections.jsonl'):
        assert (out/relative).read_text().replace(str(out),str(repeat))==(repeat/relative).read_text()
    assert read(out/'negative/summary.json')['passed']==69
    assert read(out/'negative/v7/summary.json')['passed']==77
    assert read(out/'ledger/summary.json')['passed']==11
    assert len(read(out/'preflight-controls.json')['tests'])==24
    assert read(out/'patchcheck.json')['reverse_restored']
    for log in ['sidecar.log','rust-tests.log']:
        assert '0 failed' in (out/log).read_text()
        assert '0 failed' in (repeat/log).read_text()
    assert len(list(out.glob('TEST-*/record.json')))==8
    for path in sorted(out.glob('TEST-*/record.json')):
        receipt=read(path)
        assert receipt['synthetic'] and not receipt['grant_timing'] and not receipt['identity_verified']
        assert receipt['assessment']=='indeterminate'
        assert sha(path)==sha(repeat/path.relative_to(out))
    check_list(HERE/'module.sha256',[HERE/key for key in CORE]+[out/key for key in FROZEN],create)
    files=[p for p in HERE.iterdir() if p.is_file() and p.name!='handoff.sha256']
    files+=[out/key for key in FROZEN+SUMMARY]
    files+=list(out.glob('TEST-*/record.json'))+list(out.glob('*.log'))
    files+=[HERE/'repro/observations.json',HERE/'repro-neon/v6-neon.json']
    files+=[root/'evidence.jsonl' for root in (HERE/'repro',HERE/'repro-neon',out,repeat)]
    check_list(HERE/'handoff.sha256',files,create)

if __name__=='__main__':
    assert sys.argv[1:] in ([],['--create'])
    main(bool(sys.argv[1:]))
