"""Independent, retained rejection packets. Mutates only cloned synthetic fixtures in this job."""
from copy import deepcopy
from pathlib import Path
import json
import shutil
import subprocess
import sys
from sample232 import HERE, c, put, load, crc, digest, opts

def changed(path, data):
    path.write_text(json.dumps(data,sort_keys=True,indent=2))


def modify(folder, fault, options):
    data=folder/'data'
    records=data/'capture232.jsonl'
    app=load(data/'nora219.json')
    meta=load(folder/'spec.json')
    stage=folder/'launch.log'
    rows=[json.loads(x) for x in records.read_text().splitlines()] if records.exists() else []
    first=rows[0] if rows else {}
    fresh=True
    update_records=False
    update_app=False
    if fault=='missing':
        (data/'Motion/frame-0228.png').rename(folder.parent/'omitted-frame-0228.png')
    elif fault=='extra':
        shutil.copyfile(data/'Motion/frame-0228.png',data/'Motion/frame-0288.png')
    elif fault=='linked':
        p=data/'Motion/frame-0228.png'
        p.rename(folder.parent/'linked-frame-0228.png')
        p.symlink_to(folder.parent/'linked-frame-0228.png')
    elif fault=='unlisted':
        (data/'Motion/.extra').write_bytes(b'synthetic unexpected file')
    elif fault=='truncated-transfer':
        p=data/'Motion/frame-0228.png'
        p.write_bytes(p.read_bytes()[:-17])
    elif fault=='bad-png':
        p=data/'Nora-01.png'
        p.write_bytes(p.read_bytes()[:-17])
        update_app=True
    elif fault in ('overlap02','overlap04'):
        i=264 if fault=='overlap02' else 504
        shutil.copyfile(data/f'Motion/frame-{i+1:04}.png',data/f'Motion/frame-{i:04}.png')
        update_app=True
    elif fault=='replaced':
        shutil.copyfile(data/'Motion/frame-0228.png',data/'Nora-01.png')
        update_app=True
    elif fault=='repeat-image':
        shutil.copyfile(data/'Motion/frame-0228.png',data/'Motion/frame-0229.png')
        rows[2]['rgba_crc32']=rows[1]['rgba_crc32']
        update_records=True
    elif fault=='csv-ablate':
        path=data/'route218.csv'
        text=path.read_text().splitlines()
        path.write_text('\n'.join(line+(',used231' if i==0 else ',1') for i,line in enumerate(text))+'\n')
        update_app=True
    elif fault=='bad-rt-log':
        stage.write_text(stage.read_text().replace('5038538 triangles','5038537 triangles',1))
    elif fault in ('buffers','main-buffer','mirror-buffer','buffer-alias','synthetic-extra',
                   'bool-camera','bool-period','bad-page','vehicle','wrong-mirror-pso',
                   'order','missing-row','duplicate-row','wrong-index','wrong-bits','wrong-run',
                   'epoch','epoch-mirror','serial','switch','active','pso','draw','wrong-gpu','bad-camera',
                   'bad-mirror','bad-rt','bad-seal','wrong-view','different-arm','wrong-name','zero-epoch'):
        binding=first['binding']
        if fault=='buffers':first['same_city_buffers']=False
        if fault=='main-buffer':binding['main']['pages'][1][1]-=24
        if fault=='mirror-buffer':binding['mirror']['pages'][3][2]+=2
        if fault=='buffer-alias':binding['main']['pages'][0][1]+=28
        if fault=='synthetic-extra':binding['main']['handles']=[]
        if fault=='bool-camera':binding['main']['camera']=False
        if fault=='bool-period':binding['mirror']['period']=False
        if fault=='bad-page':binding['main']['pages'].pop(9)
        if fault=='vehicle':binding['vehicles'][0][6]=0
        if fault=='wrong-mirror-pso':binding['draws_mirror'][0][1]='facade_vs + facade_fs'
        if fault=='order':rows[1],rows[2]=rows[2],rows[1]
        if fault=='missing-row':rows.pop(7)
        if fault=='duplicate-row':rows[10]=deepcopy(rows[11])
        if fault=='wrong-index':rows[1]['index']=227
        if fault=='wrong-bits':rows[1]['clock_bits']+=1
        if fault=='wrong-run':first['run']='TEST-WRONG-RUN'
        if fault=='epoch':rows[2]['binding']['main']['epoch']=2
        if fault=='zero-epoch':binding['main']['epoch']=0
        if fault=='epoch-mirror':binding['mirror']['epoch']=2
        if fault=='serial':binding['serial']+=1
        if fault=='switch':next(x for x in rows if x['index']==467)['id']=3
        if fault=='active':binding['active'].append(100)
        if fault=='pso':binding['draws_main'][0][1]='facade_vs + facade_clip_fs'
        if fault=='draw':next(d for d in binding['draws_main'] if d[0] and d[4]-d[3]>3)[4]-=3
        if fault=='wrong-gpu':first['gpu']=5
        if fault=='bad-camera':binding['main']['globals'][80]=0
        if fault=='bad-mirror':binding['mirror']['globals'][81]=0
        if fault=='bad-rt':binding['mirror']['sizes20'][1]-=16
        if fault=='bad-seal':first['seal']='0000000000000000'
        if fault=='wrong-view':binding['main']['map']=True
        if fault=='different-arm':binding['main']['origin']='FN'
        if fault=='wrong-name':rows[1]['files'][0]='Motion/frame-0459.png'
        update_records=True
    elif fault=='dup-json':
        records.write_text(records.read_text().replace('"index":150,','"index":150,"index":150,',1))
        update_app=True
    elif fault=='pose-csv':
        p=data/'flight.csv'
        s=p.read_text().splitlines()
        parts=s[211].split(',')
        parts[5]='1234.500'
        s[211]=','.join(parts)
        p.write_text('\n'.join(s)+'\n')
        update_app=True
    elif fault=='wrong-label':
        meta['label']='ArcF231-F-old'
        meta['args'][5]=meta['label']
        changed(folder/'spec.json',meta)
    elif fault=='stale-diag':
        app['diag231']={'selected':1}
        update_app=True
    elif fault=='mixed-fixture':
        meta['synthetic']=False
        changed(folder/'spec.json',meta)
    elif fault=='wireless':
        for side in ('before','after'):
            p=folder/(side+'.json')
            evt=load(p)
            evt['connection']='localNetwork'
            changed(p,evt)
    elif fault=='missing-epoch':
        p=folder/'ended.json'
        evt=load(p)
        evt['epoch']=0
        changed(p,evt)
    elif fault=='wrong-arm':
        meta['arm']='FN'
        changed(folder/'spec.json',meta)
    elif fault=='unknown':
        meta['args']+=['--ablate','f']
        changed(folder/'spec.json',meta)
    elif fault=='receipt':
        p=folder/'record.json'
        record=load(p)
        record['hashes']['data/Motion/frame-0518.png']='0'*64
        changed(p,record)
    elif fault=='receipt-summary':
        p=folder/'record.json'
        record=load(p)
        record['capture232']['readbacks']=124
        changed(p,record)
    elif fault=='cross-device':
        p=folder/'after.json'
        after=load(p)
        after['pin']='f'*64
        changed(p,after)
    elif fault=='wrong-period':
        meta['args'][-1]='two60'
        changed(folder/'spec.json',meta)
    elif fault=='wrong-library':
        options['bundle']['libs']['daylight']['F']='b'*64
    elif fault=='wrong-validator':
        options['validator_sha256']='c'*64
    elif fault=='timing-photo':
        (data/'Nora-01.png').write_bytes(b'FORBIDDEN')
    elif fault=='timing-motion':
        (data/'Motion').mkdir()
    elif fault=='timing-arg':
        meta['args']+=['--capture232','two60']
        changed(folder/'spec.json',meta)
    elif fault=='timing-log':
        stage.write_text(stage.read_text()+'S07Tiles shot=01\n')
    elif fault=='log-order':
        names=stage.read_text().splitlines()
        ix=[i for i,t in enumerate(names) if t.startswith('S07Tiles')][:2]
        i,j=ix
        names[i],names[j]=names[j],names[i]
        stage.write_text('\n'.join(names)+'\n')
    elif fault=='pending':
        stage.write_text(stage.read_text().replace('pending=false','pending=true',1))
    elif fault=='crc-conflict':
        app['files_crc32']['Motion/frame-0459.png']='00000000'
        fresh=False
        update_app=True
    elif fault=='sha-gap':
        del app['files_sha256']['Motion/frame-0518.png']
        fresh=False
        update_app=True
    elif fault=='digest-conflict':
        app['files_sha256']['Motion/frame-0518.png']='f'*64
        fresh=False
        update_app=True
    elif fault=='interrupted':
        app['interrupted']=True
        update_app=True
    else:
        raise ValueError('unknown negative '+fault)
    if update_records:
        records.write_text(''.join(json.dumps(row,separators=(',',':'))+'\n' for row in rows))
        update_app=True
    if update_app:
        if fresh:
            for filename in app['files_crc32']:
                path=data/filename
                app['files_crc32'][filename]=crc(path.read_bytes())
                app['files_sha256'][filename]=digest(path)
        changed(data/'nora219.json',app)


CASES={
    'buffers':'unordered capture232 row','main-buffer':'Wrong 232 city buffer',
    'mirror-buffer':'Wrong 232 city buffer','buffer-alias':'Wrong 232 city buffer',
    'bool-camera':'Wrong bound view','bool-period':'Wrong bound view','bad-page':'Missing 232 city pages',
    'synthetic-extra':'Wrong bound view','vehicle':'Bad vehicle transform',
    'wrong-mirror-pso':'Wrong city pipeline','bad-rt-log':'Bad 232 launch evidence',
    'csv-ablate':'Unexpected 232 CSV header',
    'wrong-label':'Out of scope','stale-diag':'Unapproved 232 profile','mixed-fixture':'Mixed test and real',
    'wireless':'Changed device or build','missing-epoch':'Missing end marker',
    'missing':'Motion entries','extra':'Motion entries','linked':'Linked or missing',
    'unlisted':'Motion entries','truncated-transfer':'Device SHA mismatch',
    'bad-png':'PNG CRC','overlap02':'Overlapping image differs 264','overlap04':'Overlapping image differs 504',
    'replaced':'Wrong raw capture CRC 150','repeat-image':'Repeated image at another index 229',
    'order':'unordered capture232 row','missing-row':'incomplete capture232 records',
    'duplicate-row':'unordered capture232 row','wrong-index':'unordered capture232 row',
    'wrong-bits':'unordered capture232 row','wrong-run':'unordered capture232 row',
    'epoch':'Scene or RT binding changed','epoch-mirror':'Scene or RT binding changed',
    'zero-epoch':'Wrong bound view','serial':'Wrong bound serial','switch':'unordered capture232 row 467',
    'active':'Wrong terrain tiles','pso':'Wrong city pipeline','draw':'Off L0 facade schedule',
    'wrong-gpu':'unordered capture232 row','bad-camera':'Wrong bound pose',
    'bad-mirror':'Wrong planar transform','bad-rt':'RT sizes','bad-seal':'unordered capture232 row',
    'wrong-view':'Wrong bound view','different-arm':'Wrong bound view','wrong-name':'unordered capture232 row',
    'dup-json':'Duplicate JSON key','pose-csv':'Off route or camera','wrong-arm':'Out of scope',
    'unknown':'Wrong spec or argv','receipt':'Incomplete, stale or damaged receipt',
    'receipt-summary':'Receipt summary changed','cross-device':'Changed device or build',
    'wrong-period':'Wrong spec or argv','wrong-library':'Unapproved library','wrong-validator':'Changed validator',
    'timing-photo':'Unexpected 232 file','timing-motion':'Unexpected 232 file',
    'timing-arg':'Wrong spec or argv','timing-log':'S07Tiles count','log-order':'Wrong tile log',
    'pending':'Wrong tile log','crc-conflict':'Mixed or damaged','sha-gap':'Incomplete 232 SHA list',
    'digest-conflict':'Device SHA mismatch','interrupted':'Unapproved 232 profile',
}


def run(out):
    assert out.parent.samefile(HERE/'samples')
    dest=out/'negative'
    dest.mkdir()
    summaries=[]
    for fault,expected in CASES.items():
        kind=('TEST-TIMING-OFF' if fault.startswith('timing-') else
              'TEST-DUSK' if fault=='wrong-period' else 'TEST-DAY')
        base=out/kind
        copy=dest/fault
        copy.mkdir()
        for item in base.iterdir():
            if item.name=='record.json' and not fault.startswith('receipt'):
                continue
            subprocess.run(['cp','-cR',item,copy/item.name],check=True)
        options=opts(out)
        modify(copy,fault,options)
        actual='UNEXPECTED ACCEPTANCE'
        try:
            c.check(copy,receipt=fault.startswith('receipt'),**options)
        except (ValueError,KeyError,OSError) as e:
            actual=str(e)
        row=dict(sample='SYNTHETIC',fault=fault,expected=expected,reason=actual,
                 passed=expected in actual,source=kind)
        summaries.append(row)
        print('OK' if row['passed'] else 'FAILED',fault,actual,flush=True)
        with (dest/'rejections.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
    put(dest/'summary.json',dict(cases=len(summaries),passed=sum(r['passed'] for r in summaries),
                                 unexpected=[r for r in summaries if not r['passed']]))
    assert all(r['passed'] for r in summaries)

if __name__=='__main__':
    run(HERE/'samples'/sys.argv[1])
