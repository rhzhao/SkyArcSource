"""Photo results with permanent image IDs and explicit repeated-pose accounting."""
from image_index import *
from collections import defaultdict
L=Path(os.environ['L'])
def found():
    index=inventory()
    groups=defaultdict(list)
    allrows=[]
    seen={};distinct={}
    for number,case in index.items():
        if not all(p.is_file() and (H/'results'/str(case[0])/(p.relative_to(H).parts[2]+'.json')).is_file()for p in case[2:]):continue
        x=inspect(case)
        label=f'{number:02}'
        group=x['group']
        scene='fixed' if group=='fixed'else 'settled' if group.startswith('settled-')else 'stream' if group.startswith('stream-')else ''
        pose=tuple(x[k]for k in ('quality','period','scene','t','x','y','z','yaw','bank','pitch'))
        main=bool(scene)
        prior=seen.setdefault((scene,pose),label)if main else None
        camera=distinct.setdefault(pose,label) if main else None
        p=dict(number=label,role=scene or group,within_protocol=prior,independent_camera=camera,**x)
        if main:
            require(x['left_source']=='A' and x['right_source']=='S07' and x['left_mode']=='A' and x['right_mode']=='S','not ordinary')
            require(x['tiles_same']is not None,'missing tile sets')
            if prior!=label:
                origin=next(r for r in allrows if r['number']==prior)
                require(all(x[k]==origin[k]for k in ('left_serial','right_serial','left_sha','right_sha')),'duplicate sample changed')
        allrows.append(p)
        groups[p['role']].append(p)
    summary=[]
    for name,cases in groups.items():
        for p in sorted(set(x['period'] for x in cases)):
            for q in sorted(set(x['quality'] for x in cases if x['period']==p)):
                part=[x for x in cases if x['period']==p and x['quality']==q]
                data=[x for x in part if not x['within_protocol']or x['within_protocol']==x['number']]
                same=sum(x['tiles_same']==True for x in data)
                different=sum(x['tiles_same']==False for x in data)
                def equal(*names):
                    return sum(all(r['left_'+k]==r['right_'+k] for k in names) for r in data)
                summary.append(dict(role=name,quality=q,period=p,numbers=len(part),unique_in_protocol=len(data),bytes_equal=sum(x['bytes_equal']for x in data),pixels_equal=sum(x['pixels']==0 for x in data),total_changed=sum(x['pixels'] for x in data),peak=max(x['peak'] for x in data),tiles_same=same,tiles_changed=different,tiles_unknown=len(data)-same-different,upload_match=equal('pending','uploads','charged'),matching_thermal=equal('thermal'),changed_ids=' '.join(x['number']for x in data if x['pixels']),tile_divergent_ids=' '.join(x['number']for x in data if x['tiles_same']==False)))
    print('numbered',len(allrows),'unique regular comparisons',len(seen),'unique regular cameras',len(distinct))
    for x in summary:
        if x['role'] in ('fixed','stream','settled'):print(*(x[k]for k in 'role quality period unique_in_protocol bytes_equal total_changed tiles_same upload_match changed_ids'.split()))
    return allrows,summary
def sealed(data):
    path=H/'blind'
    blind=rows(path/'cases.csv')
    ref=rows(H/'results/blind-key.csv')
    listing={n:k for k,n in (s.split('  ',1)for s in (path/'manifest.sha256').read_text().splitlines())}
    require(len(ref)==len(blind)==len(data)==278 and len(listing)==557,'inventory incomplete')
    files=tree(path);del files['manifest.sha256']
    require(listing==files,'blind digest drift')
    for i,(sample,key,raw) in enumerate(zip(blind,ref,data),1):
        label=f'{i:02}'
        require(sample['number']==key['number']==raw['number']==label,'order')
        require(all(v==str(raw[k])for k,v in sample.items()if k!='sequence'),'header')
        for ch in 'ab':
            arm=key['a_side']if ch=='a'else {'left':'right','right':'left'}[key['a_side']]
            require(files[ch+'/'+label+'.png']==key[arm+'_sha']==raw[arm+'_sha'],'arm digest')
        require(str(raw['pixels'])==key['pixels']and str(raw['peak'])==key['peak'],'delta')
        raw.update(a_side=key['a_side'],sequence=sample['sequence'])
if __name__=='__main__':
    data,summary=found()
    if (H/'blind').exists():sealed(data)
    if 'export'in sys.argv:
        require(len(data)==278 and 'a_side'in data[-1],'seal first')
        c.output(L/'visual.csv',data)
        c.output(L/'visual-summary.csv',summary)
