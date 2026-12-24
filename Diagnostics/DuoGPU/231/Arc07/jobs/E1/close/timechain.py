"""Read-only observations for synthetic Arc07 cases. Never a receipt or admission decision.

This companion checks the order of available controller readbacks across the
*whole* declared ledger. It reports gaps in the selected group separately.
It cannot establish completeness, real-world freshness or device identity.
"""
from pathlib import Path
import hashlib,json,sys

HERE=Path(__file__).resolve().parent
CLOCK_SHA='d8aa958f4cd01376b2f6167e3123a1941eef08a5927b8ae62a43ad50d81e34a0'
def require(ok,message):
    if not ok:raise ValueError(message)
def regular(path):
    return path.resolve()==path and path.is_file() and path.stat().st_nlink==1
def file_sha(path):
    require(regular(path),'Missing or linked test input '+path.name)
    return hashlib.sha256(path.read_bytes()).hexdigest()
def unique(pairs):
    values={}
    for key,value in pairs:
        require(key not in values,'Duplicate key '+key)
        values[key]=value
    return values
def nonfinite(value):raise ValueError('Nonfinite test value')
def load(p):
    require(regular(p),'Not a regular file '+p.name)
    return json.loads(p.read_text(),object_pairs_hook=unique,parse_constant=nonfinite)
def clock():
    # Only reuse the actual v9 representation and ledger arithmetic. No copy
    # of the collection program is edited, wrapped, replaced or monkey-patched.
    path=HERE.parent/'v9/chronology232.py'
    require(regular(path),'Missing frozen chronology')
    raw=path.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==CLOCK_SHA,'Wrong v9 chronology')
    module={'__file__':str(path),'__name__':'_closed_sample_arithmetic'}
    exec(compile(raw,str(path),'exec'),module)
    return module
K=clock()

def check_files(folder,item):
    require(folder.resolve()==folder and folder.is_dir() and HERE in folder.parents,
            'Only closed local examples may be read')
    files={}
    for p in folder.rglob('*'):
        require(not p.is_symlink(),'Linked source')
        if p.is_dir() or p==folder/'record.json':continue
        files[p.relative_to(folder).as_posix()]=file_sha(p)
    require(K['seal'](files)==item['snapshot_sha256'],'Source snapshot differs from ledger')
    return files

def observe(folder,item,ledger,pin):
    files=check_files(folder,item)
    before,spec,ended,after=[load(folder/(k+'.json')) for k in ('before','spec','ended','after')]
    require(all(type(v) is dict and v.get('synthetic') is True for v in (before,spec,ended,after)),
            'Synthetic controller examples only')
    require(K['canonical']({k:ended[k] for k in ('at','epoch')})==K['canonical'](item['ended']),
            'End marker differs from ledger')
    wall=K['bounds'](before,spec,ended,after)
    wall['debit']=K['debit'](folder,wall,ledger,pin)
    receipt=load(folder/'record.json')
    require(receipt.get('synthetic') is True and receipt.get('contract')=='E1-v9-offline' and
            receipt.get('run')==spec['label'] and receipt.get('hashes')==files and
            K['canonical'](receipt['chronology']['controller'])==K['canonical'](wall),
            'Receipt controller window does not match source')
    require(check_files(folder,item)==files,'Source changed during check')
    # The receipt is used only for equality with the raw controller times.
    # Other receipt contents are the responsibility of the unmodified v9 extra().
    return dict(before_us=wall['before_us'],spec_us=wall['launch_us'],after_us=wall['after_us'],
                before_to_spec_us=wall['launch_us']-wall['before_us'],
                spec_to_debit_us=wall['debit']['at_us']-wall['launch_us'],
                end_to_after_us=wall['after_us']-wall['ended_us'],
                label=spec['label'],arm=spec['arm'],period=spec['period'],mode=spec['kind'])

def session(scope,pin):
    if scope is None:
        require(pin is None,'Missing declared session')
        return None
    require(K['is_sha'](pin) and K['seal'](scope)==pin,'Session declaration changed')
    require(scope.get('synthetic') is True,'No production authorization')
    start=K['stamp']({'at':scope['opens']})
    end=K['stamp']({'at':scope['closes']})
    require(0<start<end,'Reversed session')
    return (start,end)

def analyse(ledger,pin,folders,pick,group,scope=None,scope_pin=None):
    """Report only. Ordinals start at one. No measured lag cap is inferred."""
    summary=K['audit_ledger'](ledger,pin)
    interval=session(scope,scope_pin)
    require(group in ('day','dusk'),'Unknown example group')
    roles=['F','FN','F'] if group=='day' else ['F','FN']
    period=0 if group=='day' else 1
    require(type(pick) is list and len(pick)==len(roles) and
            all(type(i) is int and 1<=i<=len(ledger) for i in pick) and
            pick==sorted(set(pick)),'Selected ordinals must be unique and strictly increasing')
    known={item['name'] for item in ledger if item['outcome']=='exported'}
    by_name={}
    for path in folders:
        f=Path(path)
        require(f.name in known and f.name not in by_name,'Unknown or duplicate export')
        by_name[f.name]=f
    alerts=[];unresolved=[];windows=[];edges=[];between=[]
    if interval is None:unresolved.append(dict(code='session_extent_unknown'))
    for item,w in zip(ledger,summary['windows']):
        index=item['ordinal']
        name=item['name']
        observation=observe(by_name[name],item,ledger,pin) if name in by_name else None
        if observation is None:
            unresolved.append(dict(code='missing_export' if item['outcome']=='exported' else 'ledger_times_only',
                                   ordinal=index,outcome=item['outcome']))
        win=dict(ordinal=index,name=name,outcome=item['outcome'],selected=index in pick,
                 debit_us=w['at_us'],ended_us=w['ended_us'],observation=observation)
        if interval is not None:
            # Inclusive session edges. No inferred upper bound on the age of
            # an observation within those edges. Clock resolution is 1 us.
            left=observation['before_us'] if observation else w['at_us']
            right=observation['after_us'] if observation else w['ended_us']
            if left<interval[0]:
                alerts.append(dict(code='before_session',ordinal=index,difference_us=interval[0]-left))
            if right>interval[1]:
                alerts.append(dict(code='after_session',ordinal=index,difference_us=right-interval[1]))
        windows.append(win)
    for left,right in zip(windows,windows[1:]):
        lo,hi=left['observation'],right['observation']
        edge=dict(left=left['ordinal'],right=right['ordinal'],
                  debit_idle_us=right['debit_us']-left['ended_us'],readback_gap_us=None)
        if lo is not None and hi is not None:
            difference=hi['before_us']-lo['after_us']
            edge['readback_gap_us']=difference
            if difference<=0:
                alerts.append(dict(code='readback_overlap' if difference<0 else 'readbacks_equal',
                                   left=edge['left'],right=edge['right'],overlap_us=-difference))
        else:
            unresolved.append(dict(code='readback_pair_unknown',left=edge['left'],right=edge['right']))
        edges.append(edge)
    for a,b in zip(pick,pick[1:]):
        for i in range(a+1,b):
            w=windows[i-1]
            skipped=dict(ordinal=i,name=w['name'],outcome=w['outcome'],between=[a,b],
                         readbacks_available=w['observation'] is not None)
            between.append(skipped)
            if w['outcome']=='exported':
                alerts.append(dict(code='skipped_export',**skipped))
    selected=[windows[i-1] for i in pick]
    for role,w in zip(roles,selected):
        r=w['observation']
        if r is None:unresolved.append(dict(code='missing_selected_readback',ordinal=w['ordinal']))
        elif (r['arm'],r['period'],r['mode'])!=(role,period,'nora-photos'):
            alerts.append(dict(code='group_role_mismatch',ordinal=w['ordinal']))
    actual_names=[v['name'] for v in selected]
    if scope is None:unresolved.append(dict(code='intended_group_unknown'))
    elif scope['groups'][group]!=actual_names:
        alerts.append(dict(code='selection_differs_from_declaration',expected=scope['groups'][group],
                           observed=actual_names))
    return dict(group=group,selected=pick,selected_names=actual_names,spent=summary['spent'],
                ledger_sha256=pin,session_sha256=scope_pin,declared_interval_us=interval,
                windows=windows,edges=edges,intervening=between,alerts=alerts,unresolved=unresolved,
                synthetic=True,gate=False,assessment='indeterminate',identity_verified=False,
                final_idle_observed=False,source_authenticated=False,device_repeat_authenticated=False,
                freshness_authenticated=False,install_permitted=False,grant_timing=False)

def replay(index_file,expected_sha):
    path=Path(index_file).absolute()
    require(HERE in path.parents and file_sha(path)==expected_sha,'Wrong example descriptor')
    job=load(path)
    base=path.parent
    folders=[base/name for name in job['folders']]
    plan=(load(HERE/'fixture-scope.json') if job['scope_sha256'] is not None else None)
    return analyse(load(base/'ledger.json'),job['ledger_sha256'],folders,job['pick'],job['group'],
                   plan,job['scope_sha256'])

if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Usage: python3 -I -B timechain.py scenario.json scenario-sha256')
    print(json.dumps(replay(*sys.argv[1:]),sort_keys=True,ensure_ascii=False,allow_nan=False))
