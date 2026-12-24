from screen import *
import pandas as pd
data=out/'data'
frames=[pd.read_csv(f+'.csv',dtype={'id':str}) for f in ('probe','layer2','all-probe')]
mask=[];summary=[];edges=[]
assert [len(f) for f in frames]==[31144]*3
for i,f in enumerate(frames[1:]):
    assert frames[0].iloc[:,:14].equals(f.iloc[:,:14])
for idx in ('06','40'):
    raw=frames[0]
    if idx=='06':
        use=(raw.id==idx)&(raw.x>=400)&(raw.x<510)&(raw.y>1600)&(raw.y<1740)
    else:use=(raw.id==idx)&(raw.part==7)
    a=raw[use].drop(columns=['sample_height']).copy()
    for j,h in zip([1,2],['layer2','all']):
        for fld in ['tri_d','tri_class','tri_mat']:a[h+'_'+fld]=frames[j][use][fld]
    for key in ['box_d','tri_d','layer2_tri_d','all_tri_d']:a[key[:-2]+'_hit']=(a[key]<1150).astype('int')
    assert (a.tri_hit<=a.layer2_tri_hit).all() and (a.layer2_tri_hit<=a.all_tri_hit).all()
    for m in ['native','balanced']:
        for v in [188,159,192]:
            if idx=='40' and v==192:continue
            ref='matched' if v==159 and m=='native' else 'originals'
            img=np.array(Image.open(out/f'{ref}/{v}/{m}/{idx}.png'))[:,:,:3]
            assert img.shape==(2007,2853,3)
            a[f'{m}_{v}']=img[a.y,a.x].mean(1)
        a[f'{m}_delta']=a[f'{m}_188']-a[f'{m}_159']
    mask.append(a)
    for pairid,g in a.groupby(['box_hit','tri_hit']):
        day=idx=='06'
        k=25 if day else 8
        r=dict(id=idx,box=pairid[0],mobile_tri=pairid[1],n=len(g),with_layer2=int(g.layer2_tri_hit.sum()),with_all=int(g.all_tri_hit.sum()))
        for m in ['native','balanced']:
            x=g[m+'_delta'];r.update({m+'_median':x.median(),m+'_mean':x.mean(),m+'_n_above_'+str(k):int((x>k).sum())})
        summary.append(r)
    if idx=='40':
        for x,g in a.groupby('x'):
            if x<2275 or x>2405:continue
            g=g.sort_values('y')
            if not g.box_hit.any():continue
            y=g[g.box_hit==1].y.max()
            yy=g[(g.y>=y-6)&(g.y<=y+7)]
            if len(yy)!=14 or yy.box_hit.sum()!=7:continue
            r=dict(id=idx,x=x,y_last_box=int(y),y_last_tri=int(g[g.tri_hit==1].y.max()) if g.tri_hit.any() else '')
            for m in ('balanced','native'):
                for v in ['159','188']:
                    vs=yy[f'{m}_{v}'].to_numpy();d=np.diff(vs);peak=int(np.argmax(d));r[f'{m}_{v}_dark_edge']=int(yy.iloc[peak].y);r[f'{m}_{v}_jump']=d[peak];r[f'{m}_{v}_offset']=peak-6
            edges.append(r)
pd.concat(mask).to_csv(data/'shadow-points.csv',index=False,float_format='%.5f')
s=pd.DataFrame(summary);s.to_csv(data/'shadow.csv',index=False,float_format='%.5f')
e=pd.DataFrame(edges);e.to_csv(data/'shadow-edge.csv',index=False,float_format='%.5f')
print(s.round(2).to_string(index=False))
print(len(e))
for m in ('balanced','native'):
 for v in ['159','188']:
    k=m+'_'+v
    print(k,'<=1px',sum((e[k+'_offset'].abs()<=1)&(e[k+'_jump']>3)), 'jump',e[k+'_jump'].median())
