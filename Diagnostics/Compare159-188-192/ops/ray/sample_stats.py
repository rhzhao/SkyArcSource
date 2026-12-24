from screen import *
import pandas as pd
df=pd.read_csv('probe.csv',dtype={'id':'str'})
for i,q in df.groupby('id'):
    q=q.copy()
    for v in [159,188,192]:
        img=np.array(Image.open(out/f'originals/{v}/balanced/{i}.png'))[:,:,:3]
        q[str(v)]=img[q.y,q.x].mean(1)
    q['diff']=q['188']-q['159'];q['box']=q.box_d<1150;q['tri']=q.tri_d<1150
    print(i,q.part.value_counts().head(6).to_dict(),q.world_y.min(),q.world_y.max())
    if i=='40':
       q=q[q.part==7]
    else:q=q[(q.x>=400)&(q.x<510)&(q.y>1600)&(q.y<1740)]
    print(q.groupby(['box','tri'])['diff'].describe().round(2).to_string())
    print('high diff',q[q['diff']>(8 if i=='40' else 25)].groupby(['box','tri']).size().to_dict())
    print(q[q.box].groupby(['box_x','box_y','box_z']).size().nlargest(3))
    print(q[(q.x.isin([423,439,443,451,461,2290,2300,2320,2340,2360])) & (q.y.isin([1650,810]))].drop(columns=['id','sample_height','192','mat','tri_part','tri_mat']).round(2).to_string(index=False))
