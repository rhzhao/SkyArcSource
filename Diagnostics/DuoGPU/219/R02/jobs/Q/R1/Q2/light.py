from localize import *
def get(s,t,g,f,box):
    return np.array(Image.open(root/s/t/g/f).crop(box).convert('RGB'),dtype=np.int16)
def red(im):
    r,g,b=im.transpose(2,0,1)
    return (r>=190)&(r-g>=90)&(r-b>=90)
def mean(im):
    return tuple(np.round(np.mean(im,axis=(0,1)),2).tolist())
with open('lights.csv','w') as out:
    cw=csv.writer(out)
    cw.writerow('set time file group x0 y0 x1excl y1excl redPixels maxR meanRGB'.split())
    for (s,t,f),hs in groups.items():
        if s=='Dome':box=(955,370,1900,545)
        elif s=='Nora' and f=='Nora-02.png':box=(955,370,1900,545)
        else:continue
        for g in hs:
            im=get(s,t,g,f,box)
            cw.writerow([s,t,f,g,*box,red(im).sum(),im[:,:,0].max(),mean(im)])
        if s=='Nora':
            ims=[get(s,t,g,f,box) for g in hs]
            mask=np.logical_or.reduce([red(im) for im in ims])
            print('light core',s,t,f,mask.sum(),np.any(np.ptp(np.array(ims),axis=0)[mask]!=0,axis=1).sum(),np.ptp(np.array(ims),axis=0)[mask].max(initial=0))
            print('subset',np.where(mask)[0].min(initial=200),np.where(mask)[1].min(initial=1000))
    for n,box in [(1,(30,805,575,1520)),(1,(680,1710,900,1780)),(2,(120,80,295,190)),(7,(2100,1320,2460,1450)),(8,(985,1500,987,1501))]:
        for t,i in [('Day',n),('Dusk',n+14)]:
            f=f'{i:02d}.png'
            im=get('Survey',t,'K',f,box)
            cw.writerow(['Survey',t,f,'KLM',*box,red(im).sum(),im[:,:,0].max(),mean(im)])
            if n==8:print(t,im)
            if i in (1,15):print(f,box,'all RGB>=220',np.all(im>=220,axis=2).sum())
print(open('lights.csv').read())
