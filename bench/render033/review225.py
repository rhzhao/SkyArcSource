"""Rebuild the report tables from frozen captures. Never launch, install, or touch the phone."""
from pathlib import Path
import os,sys,math,csv,hashlib,subprocess,json,re
def locations():
    v=Path('/Volumes/SkyArcStorage')
    if not v.is_mount() or not __debug__:raise RuntimeError('Mount the verified APFS volume before offline verification.')
    s=v/'Workspace/SkyArcEngine'
    h=v/'Diagnostics/DuoGPU/223/Solar01'
    root=s/'bench/render033'
    w=h/'work/solar225'
    path=dict(V=v,S=s,H=h,W=w,Y=w/'graphics/src/apple/solar219',Z=root,D=v/'Diagnostics/DuoGPU/219/R02',R=v/'Deliveries/DuoGPU219',K=s/'bench/render032',L=v/'Deliveries/DuoGPU223',I=v/'Deliveries/DuoGPU219/solar/integrations-04/R31/input',TMPDIR=v/'Temp/DuoGPU/223/Solar01')
    if any(not f.is_dir() for f in path.values()):raise RuntimeError('Missing evidence or mounted dependencies')
    os.environ.update({k:str(x) for k,x in path.items()})
    os.environ.update(SOLAR_BUILD='225',SOLAR_CPU='final225',CARGO_NET_OFFLINE='true',PYTHONDONTWRITEBYTECODE='1')
    sys.dont_write_bytecode=True
locations()
import warnings225,ledger225,sections225,opening225,site225,score225,bookends225,host225,visual225,unblind225,stage225,stream225,evidence,endings225
from duo223 import H
from duo223 import W,c,sha,require,rows,load,tree,manifest,Z,devroot
L=evidence.L
nr=evidence.nr
results=evidence.outdir
def match_cell(raw,val):
    if val is None:return raw==''
    if isinstance(val,float):
        return math.isfinite(float(raw)) and math.isclose(float(raw),val,abs_tol=1.e-10,rel_tol=1.e-13)
    return raw==str(val)
def exact(name,table):
    filename=L/(name+'.csv')
    saved=rows(filename)
    require(table and len(table)==len(saved),f'{name}: different number of records')
    columns=list(dict.fromkeys(k for v in table for k in v))
    require(set(columns)==set(saved[0]),f'{name}: different columns')
    for ix,(d,e) in enumerate(zip(table,saved),1):
        for k in columns:
            require(match_cell(e[k],d.get(k)),f'{name}: record {ix} field {k} {e[k]!r} vs {d.get(k)!r}')
    return dict(name=name,rows=len(saved),sha256=sha(filename))
def frozen():
    for line in (H/'tests/flight-analysis-before.sha256').read_text().splitlines():
        digest,filename=line.split('  ')
        require(sha(Z/filename)==digest,'pre-registered file changed')
    plan=sha(Z/'test-plan.md')
    for p in (H/'tests/series').glob('*.json'):
        r=load(p)
        require(r['script']==sha(Z/'session225.py') and r['plan']==plan and r['block']==p.stem,'registration '+p.stem)
def auxiliary():
    release=L/'offline'
    baseline=H/'tests/unwind'
    info=load(release/'validation.json')
    require(not info['package'] and not info['installed'] and sha(L/'source/source.sha256')==info['tree'],'offline fork')
    for name in ('no-faults.sha256','injected.sha256','guarded.sha256','wake.patch','injection.patch'):
        require(sha(baseline/name)==sha(release/name),'fork evidence drift')
    require(sha(release/'no-faults.sha256')==info['release'] and manifest(Path(info['source']))==(release/'no-faults.sha256').read_text(),'fork drift')
    require(sha(H/'logs/check-unwindclean.log')==info['check_ios'] and sha(H/'logs/cpu-unwindclean.log')==info['host_tests'],'test hashes')
    faults=rows(baseline/'injected.csv')+rows(baseline/'guarded.csv')
    require(len(faults)==info['testcount']==24,'fault count')
    for r in faults:
        p=baseline/r['log']
        require(sha(p)==r['sha256']and ('S07_TEST injected '+r['fault']) in p.read_text(),'wrong control')
        require((r['tag']=='guarded')==(r['exit']=='0')==(r['clean_fallback']=='True'),'fallback drift')
    for name in ['iOS','macOS']:
        raw=(baseline/f'link-final/{name}.log').read_text()
        require('Finished ' in raw and 'Recovery text present; test-only injection strings absent.' in raw,'link marker')
        h,p=next(line.split('  ',1)for line in reversed(raw.splitlines()) if re.match(r'^[a-f0-9]{64}  /',line))
        require(sha(Path(p))==h,'release binary changed '+name)
    edges=rows(L/'host-boundaries.csv')
    require(len(edges)==8 and [int(x['mib']) for x in edges]==[408,409,414,415,421,422,558,559],'boundaries')
    for x in edges:
        p=H/'logs'/x['log'];text=p.read_text()
        require(sha(p)==x['sha256'] and '1 passed; 0 failed;' in text,'boundary record')
        require((' active snapshot='in text)==bool(int(x['mask'])),'boundary route')
        require(int(x['spare_B'])==int(x['available_B'])-int(x['minimum_B']) and int(x['available_B'])==(int(x['mib'])-8)*2**20,'boundary formula')
    return {'offline/faults':faults}
def verify_ledger():
    # Re-read before/after receipts and every frozen capture, including controls.
    raw={p.parent.name for p in nr.glob('*/acquisition.json')}
    validated={p.stem for p in results.glob('*.json')}
    require(raw==validated,'capture index mismatch '+str(raw^validated))
    names=set()
    for name in sorted(raw):
        r=load(results/(name+'.json'))
        require(r==evidence.validate(name),'capture changed '+name)
        require(r['run']not in names and r['folder']==name,'duplicate capture '+name)
        names.add(r['run'])
    print('Replayed Build 225 evidence for',len(raw),'sessions',flush=True)
def report_tables():
    f=score225.run()
    return {**f,**ledger225.trial_table(f),**sections225.camera(f),**bookends225.meters(),**stream225.inspect_runs(f),**opening225.recompute(f),**stage225.analyze(),**evidence.evidence(),**endings225.ending_table()}
def report_seal():
    path=L/'SHA256SUMS'
    dig={}
    for line in path.read_text().splitlines():
        sig,name=line.split('  ',1)
        require(name not in dig and not Path(name).is_absolute() and '..' not in Path(name).parts,'bad hash inventory')
        dig[name]=sig
    actual=tree(L);del actual['SHA256SUMS']
    require(dig==actual,'delivery changed')
    print('Checked',len(dig),'report files',flush=True)
def launch_receipts():
    folders=sorted(devroot.glob('ordinary-*/park.json'))
    require(folders,'no ordinary launch')
    r=load(folders[-1]);s=load(folders[-1].parent/'recheck.json')
    original=load(devroot/'receipt.json')['device']
    require(r['arguments']==[]and r['build']==225 and r['same_usb']and s['matched'] and s['transport']=='wired'and all(s[k]==original[k]for k in ('devicePin','app','product','osBuild')),'ordinary launch receipt')
    from datetime import datetime
    latest=max([datetime.fromisoformat(load(p)['at']) for p in list(nr.glob('*/acquisition.json'))+list((H/'climate').glob('*/result.json'))])
    require(datetime.fromisoformat(r['at'])>latest,'ordinary launch earlier than tests')
    return folders[-1]
def verify(assets_only=False,partial=False):
    frozen();proof=[]
    if not partial:
        tabs={**warnings225.notices(),**host225.confirm_host(),**auxiliary(),**site225.inspect_sites(),**unblind225.unblind()}
        for name,table in tabs.items():proof.append(exact(name,table))
        data,groups=visual225.found()
        visual225.sealed(data)
        proof+=[exact('visual',data),exact('visual-summary',groups)]
        print('Recomputed image, build, signed install and fault-control records',len(proof),'tables',flush=True)
        if assets_only:return proof
        verify_ledger()
        print('Ordinary launch after tests',launch_receipts(),flush=True)
    for name,table in report_tables().items():
        if table:
            if partial:print(name,len(table),'records')
            else:proof.append(exact(name,table))
    return proof
if __name__=='__main__':
    if set(sys.argv[1:])-{'--partial','--assets','--check-sums'}:raise SystemExit('expected --partial, --assets, or --check-sums')
    if '--check-sums'in sys.argv:report_seal()
    got=verify('--assets'in sys.argv,'--partial'in sys.argv)
    if got:print('Success:',len(got),'tables,',sum(r['rows']for r in got),'records.')
