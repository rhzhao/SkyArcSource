"""Verify recorded blind IDs against evidence, crop pixels, signed deltas and report."""
import csv
from collections import defaultdict,Counter
from pathlib import Path
from PIL import Image
import numpy as np
from g3view import HERE,index,read,decode,digest,size,SIDES
def table(name):
    with (HERE/(name+'.csv')).open(encoding='utf-8',newline='') as f: return list(csv.DictReader(f))
def require(condition,msg):
    if not condition: raise RuntimeError(msg)
def main():
    idx=index()
    pairs=table('pairs'); points=table('points'); sha=table('sha')
    spots=table('spots'); adjacent=table('adjacent'); samples=table('screen_samples')
    require(len(pairs)==270 and len(sha)==540,'wrong row count')
    expected=[r['id'] for r in pairs if int(r['diff_px'])]
    require(expected==[r['id'] for r in spots] and len(expected)==17,'missing visual record')
    obs=defaultdict(list)
    for p in points: obs[p['id']].append(p)
    require(list(obs)==expected,'points order')
    n=0; evidence=[]
    for i,(r,row) in enumerate(zip(idx,pairs)):
        num=r['id']
        require(all(r[k]==row[k] for k in ('id','group','seq','L','R','width','height')),num+' row correspondence')
        for j,side in enumerate(SIDES):
            h=sha[2*i+j]
            require(h['id']==num and h['side']==side and h['file']==r[side] and h['status']=='ok' and h['sha256']==r[side+'_sha'],num+' SHA list')
        require(int(row['diff_px'])==len(obs[num]),num+' point count')
        if not obs[num]:
            require(row['verdict']=='相同' and row['max_abs']=='0' and row['x']==row['y']=='' and row['alpha_changed']=='否',num+' zero row')
            continue
        require(row['verdict']=='不同',num+' verdict')
        l,t,w,h=map(int,row['crop_xywh'].split())
        full=[]
        for side in SIDES:
            raw=read(r,side)
            require(digest(raw)==r[side+'_sha'],num+' raw SHA')
            original=decode(r,raw)
            with Image.open(HERE/row['full_'+side]) as im:
                require(original.tobytes()==im.convert('RGBA').tobytes() and original.size==im.size,num+' full '+side)
            with Image.open(HERE/row['crop_'+side]) as im:
                require(im.size==(w,h) and im.tobytes()==original.crop((l,t,l+w,t+h)).tobytes(),num+' crop '+side)
            full.append(np.asarray(original))
        a,b=full
        d=b.astype(np.int16)-a
        absolute=np.abs(d).max(axis=2)
        mask=absolute!=0
        with Image.open(HERE/row['mask']) as im: require(np.array_equal(np.asarray(im),mask*255),num+' binary mask')
        y,x=np.unravel_index(absolute.argmax(),absolute.shape)
        require((int(x),int(y),int(absolute[y,x]))==tuple(int(row[k]) for k in ['x','y','max_abs']),num+' maximum')
        require(tuple(map(int,d[y,x]))==tuple(int(row[k]) for k in ['dR','dG','dB','dA']),num+' delta')
        require(row['locator']=='evidence/'+num+'-LR-locator.png',num+' locator path')
        with Image.open(HERE/row['locator']) as im:
            ht=round(448*original.height/original.width)
            for j,s in enumerate(SIDES):
                with Image.open(HERE/row['crop_'+s]) as crop:
                    require(crop.convert('RGB').tobytes()==im.crop((452*j,ht+52,452*j+w,ht+52+h)).tobytes(),num+' montage '+s)
        require(int(mask.sum())==len(obs[num]),num+' count')
        for p,(ty,tx) in zip(obs[num],np.argwhere(mask)):
            require((int(p['x']),int(p['y']))==(tx,ty) and tuple(map(int,d[ty,tx]))==tuple(int(p[k]) for k in ['dR','dG','dB','dA']),num+' signed point')
            require(tuple(map(int,p['L_rgba'].split()))==tuple(a[ty,tx]) and tuple(map(int,p['R_rgba'].split()))==tuple(b[ty,tx]),num+' input color')
            n+=1
        evidence.append(row['locator'])
    require(len(points)==n==4212 and len(evidence)==len(set(evidence))==17,'coverage')
    required=[(a['id'],b['id']) for a,b in zip(idx,idx[1:]) if a['group']==b['group']!='K']
    require(required==[(e['prev_id'],e['id']) for e in adjacent] and len(adjacent)==236,'adjacency')
    require(sum(int(t['screen_px_prev_or_now']) for t in adjacent)==len(samples)==22,'motion samples')
    for row in adjacent:
        for s in SIDES:
            require(all(row[s+'_'+k]=='0' for k in ['repeat','unchanged_rows','unchanged_cols']),str(row))
            require(int(row[s+'_grid_min_px'])>=1069 and int(row[s+'_changed_px'])>=1506713,'freeze check')
        require(min(int(row[fld]) for fld in ['L_prev_vs_R_now_changed_px','R_prev_vs_L_now_changed_px'])>=1506713,'alignment check')
    report=(HERE/'report.md').read_text()
    refs=[r for r in report.splitlines() if 'LR-locator.png' in r and r.startswith('|[')]
    require(len(refs)==len(evidence) and all(path in ref for path,ref in zip(evidence,refs)),'report linkage')
    for i in range(0,270,15):
        f=HERE/'overview'/f'{i+1:03}-{i+15:03}-LR.png'
        with Image.open(f) as im: im.verify()
    print('OK: 540 SHA records, 270 ordered pairs, 4212 signed locations, 17 native LR crop pairs, masks and report links')
    print('OK: 236 adjacent pairs, 22 screen-space samples, 18 ordered overview sheets')
if __name__=='__main__': main()
