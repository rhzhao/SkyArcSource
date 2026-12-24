"""Link the 278 randomized records to their preassigned source pair and three blinded reads."""
from image_index import *
from collections import defaultdict,Counter
L=Path(os.environ['L'])
def unblind():
    pairs=rows(L/'visual.csv')
    qdir=H/'review'
    reads=[rows(qdir/n/f) for n,f in [('Q1','pairs.csv'),('Q2','records.csv'),('Q3','review.csv')]]
    require(len(pairs)==278 and all(len(r)==len(pairs)for r in reads),'blind row missing')
    columns=[('changed','peak'),('rgba_changed','maxRGB'),('px','max_abs')]
    detail=[]; diffs={}; catalogue=defaultdict(dict); cross=[]
    for i,(r,one,two,three)in enumerate(zip(pairs,*reads),1):
        ident=f'{i:02}'
        require(r['number']==ident,'out of order')
        a,b=('left','right')if r['a_side']=='left'else('right','left')
        rec=dict(number=ident,sequence=r['sequence'],build=r['build'],category=r['role'],quality=r['quality'],period=r['period'],sample=r['t'],a_arm=r[a+'_mode'],b_arm=r[b+'_mode'],a_lib=r[a+'_source'],b_lib=r[b+'_source'],pixels=r['pixels'],peak=r['peak'],a_hash=r[a+'_sha'],b_hash=r[b+'_sha'])
        for k,(rev,(px,peak)) in enumerate(zip([one,two,three],columns),1):
            require(all(rev[f]==r[f]for f in 'number sequence id period scene t x y z quality w h out_w out_h rt weather'.split()),'case key mismatch '+ident)
            for name in 'ab':
                require(rev[name+'_sha256']==rec[name+'_hash'],'blind identity mismatch '+ident)
            require(int(rev[px])==int(r['pixels']) and int(rev[peak])==int(r['peak']),'pixel metric mismatch '+ident)
            rec[f'Q{k}_pixels']=rev[px];rec[f'Q{k}_peak']=rev[peak]
        require(one['a_rgba_sha256']==three['a_rgba_sha256'] and one['b_rgba_sha256']==three['b_rgba_sha256'],'decode mismatch '+ident)
        different=int(r['pixels'])>0
        rec['classification']='equal'
        if different:
            pair=tuple(sorted((r['left_sha'],r['right_sha'])))
            rec['diff_first']=diffs.setdefault(pair,ident)
            if 'diagnostic' in r['role']:
                require(r['left_mode']=='A'and r['right_mode']in('P','I'),'different diagnostic type')
                rec['classification']='probe_library'
            else:
                require(i==101 and r['build']=='223' and int(r['pixels'])==32 and int(r['peak'])==3,'unexpected difference')
                rec['classification']='previous_unresolved'
        if r['independent_camera']:
            require(not different and r['tiles_same']=='True' and r['left_mode']=='A'and r['right_mode']=='S','ordinary difference')
            if r['within_protocol']==ident:
                key=catalogue[r['independent_camera']]
                require(r['role']not in key,'duplicate protocol pose')
                key[r['role']]=r
        detail.append(rec)
    for camera,modes in catalogue.items():
        if len(modes)==1: continue
        require(sorted(modes)==['settled','stream'],'unexpected overlap')
        u,v=modes['settled'],modes['stream']
        entry=dict(camera=camera,settled=u['number'],stream=v['number'],period=u['period'],quality=u['quality'],t=u['t'])
        for arm,side in zip('AS',('left','right')):
            x,y=(item(H/z[side+'_file'])for z in (u,v))
            require(x['pose']==y['pose'] and x['sha']==y['sha'] and x['tile_ids']==y['tile_ids'] and x['tile_ids']is not None,'stream differs from settled '+camera)
            for z,phase in [(x,'settled'),(y,'stream')]:
                for metric in ('sha','serial','pending','uploads','charged'):
                    entry[f'{arm}_{phase}_{metric}']=z[metric]
            entry[arm+'_same_tiles']=True
        cross.append(entry)
    c_counts=Counter(x['classification']for x in detail)
    require(len(cross)==10 and len(catalogue)==108 and sum(map(len,catalogue.values()))==118 and len(diffs)==29,'accounting')
    require(c_counts==dict(equal=217,probe_library=60,previous_unresolved=1),'classification')
    print('Verified 3 x',len(pairs),'blind records',dict(c_counts),'distinct changed pairs',len(diffs),'matched live and settled',len(cross))
    return {'blind-checks':detail,'stream-replay':cross}
if __name__=='__main__':
    for name,tab in unblind().items():
        if 'export' in sys.argv: c.output(L/(name+'.csv'),tab)
