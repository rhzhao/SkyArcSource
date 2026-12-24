"""Preflight-only failures, disqualified takes and block attempts are not performance evidence."""
from collect import *
from thermal_record import audit
from collections import Counter
def excluded(stage):
    record=[]
    for k in range(4,stage+1):
        previous=audit(k)
        if k==4:
            proof=P/'review/early-exclusion.json'
            info=load(proof);root=Path(info['root'])
            require(root==P/'R4/rejected/r4-dusk-A-thermal2' and info['files']==tree(root),'first retained capture')
            orig=load(root/'spec.json')
            new=P/'runs/r4-dusk-A'
            after=load(new/'spec.json')
            require(orig['label']!=after['label'] and all(orig[key]==after[key] for key in ('arm','period','build','kind')) and load(root/'data/nora219.json')['end_thermal']==2,'retake provenance')
            pictures=sorted((root/'data').glob('*.png'))
            require(len(pictures)==5 and all(sha(img)==sha(new/'data'/img.name) for img in pictures),'retake mismatch')
            previous.insert(0,dict(original=str(root),proof=str(proof)))
        for t in previous:
            root=Path(t['original'])
            when=load(root/'before.json')['at']
            spec=load(root/'spec.json')
            fs=rows(root/'data/flight.csv')
            transition=' / '.join(f"{r['t']}s={r['thermal']}" for j,r in enumerate(fs)if not j or r['thermal']!=fs[j-1]['thermal'])
            record.append(dict(build=k+224,at=when,type='photo',arm=spec['arm'],period=spec['period'],collector=root.name,frames=len(fs),thermal=transition,reason='热状态变化或过热，整趟保留。重采五张原图均一致。',source=t['proof']))
        for meta in sorted(P.glob(f'R{k}/rejected/*-group.json')):
            obj=load(meta)
            for f,v in obj['files'].items():require(sha(P/'results'/f)==v,'unscored block artifact')
            if not obj['observed']:
                record.append(dict(build=k+224,at=obj['rejected_at'],type='group-only',arm='',period=obj['plan']['period'],collector=obj['group'],frames=0,thermal='',reason=obj['why'],source=str(meta)))
            for name,row in obj['observed'].items():
                root=P/'runs'/name
                spec=load(root/'spec.json')
                require(tree(root)==row['record'],'unscored capture')
                record.append(dict(build=k+224,at=load(root/'before.json')['at'],type='timing',arm=spec['arm'],period=spec['period'],collector=name,frames=row['rows'],thermal=' / '.join(f'{t}s={h}'for t,h in row['thermal']),reason=obj['why'],source=str(meta)))
    for f in P.glob('device/*/checked.json'):
        v=load(f)
        if v['heat']>=2:
            spec=load(f.parent/'before.json')
            if spec['build']<=stage+224:
                record.append(dict(build=spec['build'],at=spec['at'],type='preflight',arm='',period='',collector=v['tag'],frames=0,thermal=str(v['heat']),reason='预检达到暂停线，未开始该趟。',source=str(f)))
    return sorted(record,key=lambda r:r['at'])
def coverage(stage,keys,record):
    keep=set()
    for k in range(4,stage+1):
        keep.update(Path(v['original']).parent.parent.name for v in rows(P/f'R{k}/key.csv'))
    for tag in keys:keep.update(load(P/'results'/(tag+'-intent.json'))['names'])
    skip={r['collector'] for r in record if r['type']in ('photo','timing')}
    require(not skip&keep,'overlap')
    all_names={d.name for d in P.glob('runs/*') if d.is_dir() and load(d/'spec.json')['build']<=stage+224}|{d.name for k in range(4,stage+1)for d in P.glob(f'R{k}/rejected/*')if d.is_dir()and(d/'spec.json').exists()}
    require(keep|skip==all_names,'unaccounted for '+str(sorted(all_names^ (keep|skip))))
    return len(keep),len(skip)
if __name__=='__main__':
    k=int(sys.argv[1]);record=excluded(k)
    print([(v['collector'],v['frames'],v['thermal']) for v in record])
    if k==4 or len(sys.argv)>2:print('kept / excluded',coverage(k,sys.argv[2:]or['four1'],record))
