"""Run unchanged v9 on CPU-only synthetic day packages. No natural-scene claims."""
import json,sys
from fixture_support import (C,M,K,N,DAY,S9,NE,E2,Output,historical_inputs,inputs,
                             ledger_for,metadata,need,options,pinned,read,read_lines,sha,source)

ONE_PIXEL='8ac4d81b3a4f5e7afa6bea6678ae92ad2f05c0620d95a934ac2d4122c6e10289'
EXPECTED=list(N['expected232'](0))
ORDER=[(0,2),(0,1),(2,1)]
def check_case(out,tag,folders,ledger,indices,expected):
    parent=out.root/tag
    out.put(parent/'ledger.json',ledger)
    for i in indices:
        r=out.receipt(folders[i],ledger)
        cap=r['capture232']
        need(r['period']==0 and r['rows']==690 and r['uniforms_v9']['frames']==123 and
             cap['readbacks']==123 and cap['image_files']==125 and
             cap['windows']==[[228,287],[459,518]],'Day receipt incomplete')
        need([(v['index'],v['serial'],v['marker'],v['files']) for v in cap['frames']]==EXPECTED,
             'Wrong capture positions')
    for f in folders:
        for i,_,_,names in EXPECTED:
            if len(names)==2:
                a,b=[(f/'data'/name).read_bytes() for name in names]
                need(i in (264,504) and a==b,'02/04 overlap bytes differ')
    # The frozen compare implementation calls extra for every folder. No
    # substitution, decoding shortcut, or monkey-patching of image functions.
    result=out.comparison(folders,ledger)
    out.put(parent/'comparison.json',result)
    pairs=result['pairs']
    need(result['F_pair_compared'] and len(result['separation']['pairwise'])==3 and
         [(p['left'],p['right']) for p in pairs]==ORDER[:len(expected)] and
         [p['decoded_equal'] for p in pairs]==expected,'Day branch order')
    changes=[]
    for p in pairs:
        need([(r['index'],r['serial'],r['files']) for r in p['frames']]==
             [(i,s,files) for i,s,_,files in EXPECTED],'Day pair coverage')
        changed=[r for r in p['frames'] if r['nonzero_pixels']]
        need(len(changed)==int(not p['decoded_equal']),'Unexpected changed frame count')
        if changed:
            row=changed[0]
            need((row['index'],row['serial'],row['nonzero_pixels'],row['signed_sha256'])==
                 (459,520,1,ONE_PIXEL) and row['maximum']==91 and row['alpha_pixels']==0,
                 'Wrong signed one-pixel fixture')
            changes.append(dict(left=p['left'],right=p['right'],frame=row))
    response=dict(folders=[f.relative_to(out.root).as_posix() for f in folders],
                  ledger_sha256=K['seal'](ledger),comparison=result['comparison'],
                  pair_order=[[p['left'],p['right'],p['decoded_equal'],len(p['frames'])] for p in pairs],
                  images_per_run=125,readbacks_per_run=123,overlap_bytes_equal=[264,504],
                  day_clock_pairs=result['separation']['pairwise'],changes=changes,
                  F_pair_compared=result['F_pair_compared'],repeat_F_checked=False,
                  assessment=result['assessment'],grant_timing=False,comparison_sha256=sha(parent/'comparison.json'))
    out.put(parent/'case.json',response)
    print(tag,response['comparison'],len(pairs),flush=True)
    return response

def altered(out,tag,index,donor,base):
    folder=out.copy(tag,DAY[index],original=base[index])
    src=source(donor)
    rel='data/Motion/frame-0459.png'
    out.owned(folder/rel).write_bytes((src/rel).read_bytes())
    rows=read_lines(folder/'data/capture232.jsonl')
    old=next(row for row in read_lines(src/'data/capture232.jsonl') if row['index']==459)
    current=next(row for row in rows if row['index']==459)
    need(current['files']==old['files'] and current['rgba_crc32']!=old['rgba_crc32'],'Wrong donor fixture')
    current['rgba_crc32']=old['rgba_crc32']
    out.lines(folder/'data/capture232.jsonl',rows)
    out.inner(folder)
    return folder

def refuse(out,tag,folder,ledger,expected):
    out.put(folder.parent/'ledger.json',ledger)
    try:C['check'](folder,**options(ledger))
    except ValueError as exc:
        need(type(exc) is ValueError and expected in str(exc),'Unexpected error '+str(exc))
        r=dict(reason=str(exc),classification='structural rejection',synthetic=True,grant_timing=False)
        out.put(folder.parent/'case.json',r)
        print(tag,str(exc),flush=True)
        return r
    raise ValueError('Negative case unexpectedly accepted '+tag)

def main(destination):
    out=Output(destination)
    initial=historical_inputs()
    out.put(out.root/'sources.json',dict(**inputs(),archive=initial))
    need(len(EXPECTED)==123 and sum(len(v[3]) for v in EXPECTED)==125 and
         [i for i,*_,names in EXPECTED if len(names)==2]==[264,504],'Wrong day set')
    primary=[]
    for name in DAY:
        f=out.copy('all-equal',name)
        # Use v9's already sealed 67-word synthetic series, with v7 PNGs.
        meta=pinned(S9/'day-metadata'/name/'data/capture232.jsonl')
        out.owned(f/'data/capture232.jsonl').write_bytes(meta.read_bytes())
        out.inner(f)
        primary.append(f)
    ledger=ledger_for(primary)
    same=check_case(out,'all-equal',primary,ledger,range(3),[True,True,True])
    need(same['comparison']=='identical decoded RGBA only','Unexpected primary outcome')
    external=read(NE/'verify_v9_results.json')['6_day_period0_and_pixels']
    external2=read(pinned(E2/'v9.json'))['day_60_60']
    need(same['pair_order']==external['D1_day_identical_triplet']['pair_order'] and
         [p['within_100us'] for p in same['day_clock_pairs']]==external2['within_100us'],
         'Independent archive comparisons differ')
    f2=altered(out,'reference-drift',2,'TEST-DAY-ONE-PIXEL-F',primary)
    mixed=[primary[0],primary[1],f2]
    drift=check_case(out,'reference-drift',mixed,ledger_for(mixed),[2],[False])
    need(drift['comparison']=='indeterminate, repeated F output changed','Drift did not stop comparison')
    fn=altered(out,'candidate-difference',1,'TEST-DAY-ONE-PIXEL-FN',primary)
    # FN changes the third receipt's ledger prefix, so reissue F2 only in
    # this separate synthetic example. The first receipt remains identical.
    tail=out.copy('candidate-difference',DAY[2],original=primary[2])
    right=[primary[0],fn,tail]
    candidate=check_case(out,'candidate-difference',right,ledger_for(right),[1,2],[True,False,False])
    need(candidate['comparison']=='different decoded RGBA','Missed candidate difference')
    extra=out.copy('motion-extra',DAY[0],original=primary[0])
    out.owned(extra/'data/Motion/unexpected.bin').write_bytes(b'synthetic extra file')
    negative={'extra':refuse(out,'motion-extra',extra,ledger,'Missing, linked or unexpected Motion entries')}
    for idx in (264,504):
        tag='motion-mismatch-'+str(idx)
        changed=out.copy(tag,DAY[0],original=primary[0])
        target=changed/'data/Motion'/f'frame-{idx:04}.png'
        out.owned(target).write_bytes((changed/'data/Motion'/f'frame-{idx+1:04}.png').read_bytes())
        out.inner(changed)
        mismatch_ledger=[metadata(changed,1),*ledger[1:]]
        negative[str(idx)]=refuse(out,tag,changed,mismatch_ledger,'Overlapping image differs '+str(idx))
    history=M['replay'](M['HISTORY_ROOT'])
    out.put(out.root/'historical-229.json',history)
    historical=dict(nonzero_pixels=[v['nonzero_pixels'] for v in history],
                    maximum=[v['maximum'] for v in history],
                    same_sign_ratios=[v['historical_overlap']['same_sign_ratio'] for v in history])
    need(historical==external['D5_replay_229_FT_F'] and historical_inputs()==initial,'History control changed')
    result=dict(offline_only=True,synthetic=True,grant_timing=False,install_permitted=False,gate=False,
                source_authenticated=False,identity_verified=False,repeat_F_checked=False,assessment='indeterminate',
                all_equal=same,reference_drift=drift,candidate_difference=candidate,negative=negative,
                historical_229=historical,actual_device_runs=0)
    out.put(out.root/'summary.json',result)
    print(json.dumps(dict(summary_sha256=sha(out.root/'summary.json'),controls=historical,
                          assessment='indeterminate',grant_timing=False),sort_keys=True),flush=True)
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Usage: python3 -B day_check.py day | tmp/new-name')
    main(sys.argv[1])
