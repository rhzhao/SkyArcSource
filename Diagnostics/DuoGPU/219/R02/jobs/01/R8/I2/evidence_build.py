"""Build evidence and minimal patches from the frozen sources, with no package access."""
import csv
import re
import hashlib
from pathlib import Path
import runpy
import json
import snapshot
import patch
import map_patch

D=patch.D
HERE=patch.HERE
REV=D/'reviews/R7/01'
P=D/'jobs/01/R7/I2'
J=D/'jobs'
E=HERE/'evidence'
W=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
MANUAL=Path('/Volumes/SkyArcStorage/SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()



def verify_delta(filename,parents,result):
    """Apply each unified hunk in memory, with exact line numbers and no fuzz."""
    seen=set()
    lines=(HERE/filename).read_bytes().splitlines(True)
    i=0
    while i<len(lines):
        before,after=lines[i:i+2]
        assert after.startswith(b'+++ b/')
        name=after[6:-1].decode()
        assert name not in seen
        seen.add(name)
        inputs=[base/name for base in parents if (base/name).is_file()]
        if before==b'--- /dev/null\n':
            assert not inputs
            original=[]
        else:
            assert before==b'--- a/'+name.encode()+b'\n'
            original=inputs[0].read_bytes().splitlines(True)
        i+=2
        final=[]
        consumed=0
        while i<len(lines) and lines[i].startswith(b'@@'):
            header=re.fullmatch(rb'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@\n',lines[i])
            start,n,target,m=(int(v or 1) for v in header.groups())
            start-=int(n!=0)
            assert consumed<=start
            final.extend(original[consumed:start])
            consumed=start
            assert len(final)==target-int(m!=0)
            i+=1
            while n or m:
                op,row=lines[i][:1],lines[i][1:]
                assert op in (b' ',b'-',b'+')
                if op!=b'+':
                    assert original[consumed]==row
                    consumed+=1
                    n-=1
                if op!=b'-':
                    final.append(row)
                    m-=1
                assert min(n,m)>=0
                i+=1
        final.extend(original[consumed:])
        assert b''.join(final)==(result/name).read_bytes(),name
    print('Exact in-memory patch',filename,len(seen))
    assert seen


def main():
    inputs=[W/n for n in ('AGENTS.md','Architecture/DevelopmentCycle.md','Architecture/DynamicWorldCache.md',
                         'bench/render032/CONTRACT.md')]+[MANUAL,REV/'decision.md',REV/'input.sha256']
    contract=inputs[3].read_text()
    for path in (D/'baseline/A1.sha256',D/'baseline/218.sha256',MANUAL):
        assert sha(path) in contract
        inputs.append(path)
    for line in (D/'baseline/A1.sha256').read_text().splitlines():
        value,name=line.split()
        path=D/'baseline/A1'/name
        assert sha(path)==value
        inputs.append(path)
    print('Contract, manual, 218 manifest, seven A1 files match')
    scene=(snapshot.S/patch.APPLE/'scene.rs').read_text()
    construct=scene[scene.index('let raster = Programs::new(d, false)?;'):]
    calls=['Programs::new(d, false)','Programs::new(d, true)','Programs::nocturnal(d)',
           'Programs::daylight(d)','Programs::clear_dusk(d)']
    order=[construct.index(k) for k in calls]
    assert order==sorted(order) and all(construct.count(k)==1 for k in calls)
    pipeline=(J/'01/R8/C03/src/edits/20_pipe_libs.new').read_text()
    assert pipeline.count('Self::library(')==5 and '-> Result<Pipe, String>' in pipeline.split('fn night_town(')[1]
    assert pipeline.count('next_programs_seq()')==1 and pipeline.count('constructed(lib, p.seq219)')==1
    print('218 + C03 Programs construction order 0,1,4,2,3 pinned. Stand-alone night Pipe excluded.')
    for review in ('N01','J01'):
        src=J/'01/R7'/review/'report.md'
        inputs.append(src)
        assert str(src)+' '+sha(src) in (REV/'decision.md').read_text()
        assert (HERE/'originals'/(review+'.md')).read_bytes()==src.read_bytes()
        print('Verbatim',review,sha(src))
    assert sha(REV/'input.sha256') in (REV/'decision.md').read_text()
    delivery=P/'SHA256SUMS'
    assert sha(delivery)=='0c683d0731558c33dc56b743d19689536b15c49019d9220218b376af52f2530a'
    inputs.append(delivery)
    final={}
    for line in delivery.read_text().splitlines():
        h,f=line.split(None,1)
        assert sha(P/f)==h and f not in final
        final[f]=h
    count=0
    drift={}
    total=0
    for line in (REV/'input.sha256').read_text().splitlines():
        value,name=line.split(None,1)
        assert sha(REV/'input'/name)==value
        total+=1
        if name=='I2/SHA256SUMS':
            assert value==sha(delivery)
        elif name.startswith('I2/'):
            frozen=REV/'input'/name
            path=P/name[3:]
            assert sha(frozen)==value and sha(path)==final[name[3:]]
            if final[name[3:]]!=value:
                drift[name]=dict(review=value,delivery=sha(path))
                inputs.extend([frozen,path])
            count+=1
    assert count==len(final)==91 and total==191
    assert not drift
    (E/'parent_comparison.json').write_text(json.dumps(drift,indent=2)+'\n')
    print('R7 review manifest verified',total,'delivery verified',count,
          'common bytes',count-len(drift),'document/receipt differences only',list(drift))
    for key in set(patch.SHA)|set(map_patch.FILES[:-1]):
        path=snapshot.S/key
        assert sha(path)+'  '+key in (D/'baseline/218.sha256').read_text().splitlines()
        inputs.append(path)
    inputs.extend((snapshot.S/patch.APPLE).glob('*.rs'))
    inputs.append(snapshot.S/'graphics/build.rs')
    inputs.extend(snapshot.S/k for k in runpy.run_path(str(J/'05/R6/V1/patch.py'))['INPUTS'])
    inputs.extend(J/'01/R8/I1'/k for k in runpy.run_path(str(J/'01/R8/I1/patch.py'))['FILES'])
    for item in ('01/R8/I1/api.md','01/R8/I1/patch.py','01/R8/C03/api.md','01/R8/C03/patch.py',
                 '02/R5/G1/patch.py','02/R5/G1/host_hooks.py','02/R5/G1/gp219.rs',
                 '02/R5/G1/selector_policy.py','02/R5/G1/gc3.json','02/R5/G1/gc3_deltas.json',
                 '05/R6/V1/patch.py','05/R6/V1/api.md','05/R6/V1/v219.rs','05/R6/V1/collector.py',
                 '05/R6/V3/api.md','05/R6/V3/v3.rs','05/R6/V3/host_hooks.py','05/R6/V3/patch.py',
                 '05/R6/V3/verify.py','05/R6/V3/merge_probe.py','05/R6/V3/inventory.py','05/R6/V1/c04b219.rs'):
        inputs.append(J/item)
    for name in ('balB1','balD1','natB1','natD1',*['cmpMap'+str(i) for i in range(1,9)]):
        root=D/'frames/b221'/('map' if name.startswith('cmpMap') else 'timed')/name
        runs=[p for p in root.glob('01-*') if (p/'complete.json').is_file()]
        assert len(runs)==1
        stamp=runs[0]/'complete.json'
        assert sha(stamp)==json.loads((E/'tails'/(name+'.json')).read_bytes())['receipt_sha256']
        inputs.append(stamp)
    inputs.extend(p for p in (J/'01/R8/C03/src').rglob('*') if p.is_file())
    inputs.extend(Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/duo-now/runs/dSta11/data')/f
                  for f in ['flight.csv','nora.csv','route218.csv','stages.csv'])
    for name in ['changes.patch','motion/changes.patch','map_cut219.rs','patch.py','duo-nora.py','duo-meter-export.py','probe.rs','entry_diag.py']:
        assert sha(HERE/name)==sha(P/name)
        inputs.append(P/name)
    for folder,output in [('full',None),('motion/full',None),('opt-in','map-r7-to-r8.diff'),
                           ('ledger/full','ledger-r7-to-r8.diff'),('use/full','use-r7-to-r8.diff')]:
        names=lambda d:sorted(str(p.relative_to(d)) for p in d.rglob('*') if p.is_file())
        files=names(HERE/folder)
        assert files==names(P/folder)
        changes=[]
        for name in files:
            old=P/folder/name
            inputs.append(old)
            src=HERE/folder/name
            if not output:
                assert old.read_bytes()==src.read_bytes()
            if old.read_bytes()!=src.read_bytes():
                changes.append(snapshot.diff(name,old.read_text(),src.read_text()))
        if output:
            assert changes
            (HERE/output).write_text(''.join(changes))
        print(folder,'changed',len(changes),'of',len(files))
    delta=[]
    for name in ('map_cut219.rs','map_patch.py','duo-map-cut.py','map_replay.py',
                 'ledger_guard.py','ledger_patch.py','binding.py','tail_diag.py','cause.py','use_patch.py','snapshot.py',
                 'cause_slot.rs','cause_patch.py','use_ticket.rs','use_receipt.py'):
        old=P/name
        if old.is_file():
            inputs.append(old)
        delta.append(snapshot.diff(name,old.read_text() if old.is_file() else None,(HERE/name).read_text()))
    (HERE/'r7-to-r8.diff').write_text(''.join(delta))
    verify_delta('changes.patch',[snapshot.S],HERE/'full')
    for diff,folder in [('motion/changes.patch','motion/full'),('ledger.patch','ledger/full'),('map.patch','opt-in'),('use.patch','use/full')]:
        verify_delta(diff,[HERE/'full',snapshot.S],HERE/folder)
    verify_delta('r7-to-r8.diff',[P],HERE)
    verify_delta('map-r7-to-r8.diff',[P/'opt-in'],HERE/'opt-in')
    verify_delta('ledger-r7-to-r8.diff',[P/'ledger/full'],HERE/'ledger/full')
    verify_delta('use-r7-to-r8.diff',[P/'use/full'],HERE/'use/full')
    verify_delta('cause.patch',[HERE/'opt-in'],HERE/'cause/full')
    pin=runpy.run_path(str(J/'05/R6/V3/verify.py'))['I2_SHA']
    assert pin==sha(HERE/'duo-nora.py')
    print('05/R6/V3 I2_SHA matches',pin)
    with (HERE/'impact.csv').open(newline='') as f:
        rows=list(csv.reader(f))
    assert all(len(r)==7 for r in rows)
    print('Object impact rows',len(rows)-1)
    (E/'inputs.sha256').write_text(''.join(f'{sha(p)}  {p}\n' for p in sorted(set(inputs))))


if __name__=='__main__':
    main()
