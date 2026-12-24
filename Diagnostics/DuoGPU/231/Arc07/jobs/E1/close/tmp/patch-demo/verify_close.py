"""Verify the handoff against its externally retained digest. Read only."""
from pathlib import Path
import hashlib,json,re,runpy,sys

HERE=Path(__file__).resolve().parent
V9_PIN='6e05a21b4cf466f17edd8ca2d1966a57b83c4bc7633db11e0f4e889d4442dc3c'
def need(condition,reason):
    if not condition:raise ValueError(reason)
def digest(p):
    need(p.is_file() and p.resolve()==p and p.stat().st_nlink==1,'Unexpected file '+str(p))
    return hashlib.sha256(p.read_bytes()).hexdigest()
def check_list(listing,pin):
    need(digest(listing)==pin,'Changed '+listing.name)
    inventory={}
    for line in listing.read_text().splitlines():
        d,name=line.split('  ',1)
        rel=Path(name)
        need(not rel.is_absolute() and rel.as_posix()==name and '..' not in rel.parts and
             name not in inventory and re.fullmatch(r'[a-f0-9]{64}',d),'Malformed list')
        need(digest(listing.parent/name)==d,'Changed member '+name)
        inventory[name]=d
    need(len(inventory)>0,'No members')
    return inventory
def parse(p):return json.loads(p.read_text())
def main(pin):
    checked=check_list(HERE/'handoff.sha256',pin)
    actual=set()
    for p in HERE.iterdir():
        if p.name in ('tmp','handoff.sha256'):continue
        need(not p.is_symlink(),'Linked root file')
        if p.is_file():actual.add(p.name)
        else:
            need(p.is_dir() and p.name in ('day','chain'),'Unexpected output '+p.name)
            for child in p.rglob('*'):
                need(not child.is_symlink(),'Unexpected link')
                if not child.is_dir():actual.add(child.relative_to(HERE).as_posix())
    need(set(checked)==actual,'Incomplete inventory')
    previous=check_list(HERE.parent/'v9/handoff.sha256',V9_PIN)
    need(len(previous)==567,'Unexpected v9 source state')
    for area in ('day','chain'):
        receipt=parse(HERE/area/'execution.json')
        record=parse(HERE/area/'summary.json')
        need(receipt['returncode']==0 and not receipt['stderr'] and
             receipt['summary_sha256']==checked[area+'/summary.json'] and
             all(checked[n]==d for n,d in receipt['source_hashes'].items()),
             'Changed CPU receipt '+area)
        need(all(record[k] is False for k in ('gate','grant_timing','install_permitted','source_authenticated'))
             and record['assessment']=='indeterminate','Unexpected authorization')
    t=runpy.run_path(str(HERE/'timechain.py'))
    canonical=t['K']['canonical']
    replay=t['replay']
    results=parse(HERE/'chain/summary.json')
    count=0
    for job in sorted((HERE/'chain').glob('*/scenario.json')):
        state=replay(str(job),checked[job.relative_to(HERE).as_posix()])
        old=parse(job.parent/'observations.json')
        need(canonical(state)==canonical(old),'Time replay differs '+job.parent.name)
        need(state['gate'] is False and state['grant_timing'] is False and state['freshness_authenticated'] is False,
             'Unexpected positive assertion')
        count+=1
    need(count==15,'Missing scenarios')
    day=HERE/'day/all-equal'
    plan=parse(HERE/'fixture-scope.json')
    observed=t['analyse'](parse(day/'ledger.json'),results['day']['ledger_sha256'],
                          [day/k for k in plan['groups']['day']],[1,2,3],'day',plan,results['fixture_declaration_sha256'])
    need(canonical(observed)==canonical(results['day']),'Day chain observations differ')
    for k,answer in [('all-equal',[True,True,True]),('reference-drift',[False]),('candidate-difference',[True,False,False])]:
        compare=parse(HERE/'day'/k/'comparison.json')
        need([pair['decoded_equal'] for pair in compare['pairs']]==answer and
             all(len(pair['frames'])==123 for pair in compare['pairs']) and
             not compare['repeat_F_checked'] and not compare['grant_timing'],'Recorded day branches '+k)
    print(json.dumps(dict(files=len(checked),handoff_sha256=pin,v9_files=len(previous),
                          dusk_cases_replayed=count,day_clock_rows=len(observed['windows']),
                          image_checks='previous CPU receipt and stored results only',
                          gate=False,grant_timing=False,assessment='indeterminate'),sort_keys=True))
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python3 -I -B verify_close.py handoff-sha256')
    main(sys.argv[1])
