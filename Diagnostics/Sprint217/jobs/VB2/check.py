"""Low priority, input CSV and manifest audit only. No image decoding."""
from pathlib import Path
import csv,json,re
from collections import Counter
J=Path(__file__).resolve().parent
T=J.parents[1]/'stock'/'run'
def rows(folder,filename):
    with (folder/filename).open() as f: return list(csv.DictReader(f))
views={2:'1851,499,2211,759',3:'2432,712,2792,972',9:'0,1100,1170,2007',11:'850,0,2550,1600',12:'630,1695,1100,2007',15:'overview + 2270,300,2853,818',16:'1350,390,2600,1270',17:'1720,510,2840,1510',18:'1471,684,1831,944',19:'500,520,1520,1460',20:'overview',21:'775,528,1245,862',23:'overview',25:'overview',26:'630,1695,1100,2007',27:'overview + 1335,425,2050,922',28:'overview',43:'2049,120,2853,900',45:'557,504,1027,838',49:'453,460,1473,1240'}
for i in [8,22,36,50]: views[i]='685,1190,1115,1720'
views[22]+=' + overview + 170,63,610,363'
for i in [10,24,38,52]: views[i]='425,420,1225,812'
views[24]+=' + overview'
def check(q):
    path=T/f'Checked-photo-{q}-base'
    if not (path/'ok').exists():
        print('not complete or absent',path)
        return
    print(path)
    inputs=json.loads((path/'inputs.json').read_text())
    print(inputs['aircraft'],inputs['spec'],inputs['base'], inputs['binary'])
    log=(path/'log').read_text().splitlines()
    r=rows(path,'raw.csv')
    diff=rows(path,'diff.csv')
    allids=sorted(set(a['id'] for a in r))
    print(len(r),len(diff),len(allids), 'image arms',[(arm,len(list((path/arm).glob('*.png')))) for arm in ['A','B','repeatAA','repeatBB']])
    print(Counter(tuple(a[k] for k in ('weather','vis','lib','quality','heat','pending')) for a in r))
    print(Counter((z['arm'],z['sea'],z['skip']) for z in r))
    print('skip serial',[(z['id'],z['serial']) for z in r if z['skip']=='1'])
    assert all(str(i)==a['serial'] for i,a in enumerate(r,1))
    seas=[(s[4:],log[j-1]=='211 clear elided mirror') for j,s in enumerate(log) if s.startswith('SEA ')]
    assert seas==[(f"{a['id']} {a['ms']} B {a['slot']} skip={str(a['skip']=='1').lower()}",a['skip']=='1') for a in r if a['arm']=='B']
    assert sum(a['skip']=='1' for a in r)==log.count('211 clear elided mirror')
    print('matched SEA and clear events',len(seas),log.count('211 clear elided mirror'))
    byid=[]
    for ident in allids:
        rr=[a for a in r if a['id']==ident]
        dd=[a for a in diff if a['id']==ident]
        assert [(a['arm'],a['slot']) for a in rr]==list(zip('ABBA','0123'))
        assert len({tuple(a[k] for k in ('id','ms','weather','vis','lib','quality')) for a in rr+dd})==1
        assert [a['pair'] for a in dd]==['AA','BB','AB','AB2']
        entry={k:rr[0][k] for k in ('id','ms','weather','vis','lib','quality')}
        entry['serial_ABBA']='-'.join([rr[0]['serial'],rr[-1]['serial']])
        entry['skip_ABBA']=''.join(a['skip'] for a in rr)
        entry['visual_area_xyxy']=views.get(int(ident),'') if q==2 else ''
        for a in dd:
            entry.update({a['pair']+'_'+k:a[k] for k in ('n','gt8','gt32','peak','x','y','alpha')})
        for idx,arm in enumerate(['A','B','repeatAA','repeatBB']):
            file=path/arm/(ident+'.png')
            assert file.exists()==(idx<2 or int(dd[idx-2]['n'])>0)
            entry[arm]=str(file) if file.exists() else ''
        byid.append(entry)
    for e in byid:
        aa,bb,ab,ab2=(int(e[k+'_n']) for k in ['AA','BB','AB','AB2'])
        e['self_n']=aa+bb
        e['both_rounds_n_uppercheck']=min(ab,ab2)
        e['both_rounds_peak_uppercheck']=min(int(e[k+'_peak']) for k in ['AB','AB2'])
        e['exact_disjoint']=(aa*bb==0 and abs(ab-ab2)==aa+bb)
    if all(e['exact_disjoint'] for e in byid):
        for lo,hi in [(1,56),(1,14),(15,28),(29,42),(43,56)]:
            selection=[e for e in byid if lo<=int(e['id'])<=hi]
            if selection:
                print('common by count identity',lo,hi,sum(e['both_rounds_n_uppercheck'] for e in selection),max(e['both_rounds_peak_uppercheck'] for e in selection))
    if q==2:
        assert allids==[f'{k:02d}' for k in range(1,57)]
        print('viewed',len(views), sorted(views))
    with (J/f'coverage-q{q}.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(byid[0]))
        w.writeheader()
        w.writerows(byid)
    for lo,hi in [(1,56),(1,14),(15,28),(29,42),(43,56)]:
        print('id',lo,hi,'pairs / nonzero / pixels gt8 gt32 alpha / peak')
        for pair in ['AA','BB','AB','AB2']:
            sub=[a for a in diff if a['pair']==pair and lo<=int(a['id'])<=hi]
            if not sub: continue
            print(pair,len(sub),sum(int(a['n'])>0 for a in sub),*[sum(int(a[k]) for a in sub) for k in ('n','gt8','gt32','alpha')],max(int(a['peak']) for a in sub))
    for pair in ['AB','AB2']:
        sub=[a for a in diff if a['pair']==pair and int(a['id']) not in (12,21,45)]
        print('outside 12/21/45',pair,sum(int(a['n']) for a in sub), max(int(a['peak']) for a in sub))
    print('identical both arms',[e['id'] for e in byid if (e['AB_n'],e['AB2_n'])==('0','0')])
    if q==2:
        stage=T/'Checked-stages-2-daydusk'
        meta=json.loads((stage/'inputs.json').read_text())
        assert all(meta[k]==inputs[k] for k in ['binary','sources','control','left_sea','right_sea','aircraft','base'])
        sr=rows(stage,'raw.csv')
        ss=rows(stage,'stages.csv')
        mirror={(s['id'],s['repeat']) for s in ss if s['stage']=='Planar reflection' and float(s['f_ms'])>0 and float(s['v_ms'])>0}
        print('unique reflection rows',len(mirror),len(sr))
        print(Counter((a['id'],a['arm'],a['skip'],(a['id'],a['serial']) in mirror) for a in sr))
check(2)
check(1)
