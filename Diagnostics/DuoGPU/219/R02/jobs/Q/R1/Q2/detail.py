from inspect_frames import *
def detail(s,t,num,g,box,label='detail',zoom=1):
    f=('Nora-' if s=='Nora' else '')+f'{num:02d}.png'
    im=Image.open(root/s/t/g/f).crop(box).convert('RGB')
    if zoom>1: im=im.resize((im.width*zoom,im.height*zoom),Image.Resampling.NEAREST)
    save(im,f'{s}/{t}/{label}/{f}')
if __name__=='__main__':
    for n,box in [(1,(270,1430,1410,2007)), (4,(1590,1110,2120,1640)),(8,(490,1100,1130,1660)),(10,(0,1330,1530,1840)),(7,(1740,1100,2620,2000)), (9,(1850,0,2750,360))]:
        for t,i in [('Day',n),('Dusk',n+14)]: detail('Survey',t,i,'K',box)
    for t in ('Day','Dusk'):
        for n,box in [(3,(2050,586,2116,630)),(4,(574,734,640,778))]:
            f=f'Nora-{n:02d}.png'
            cmp=compare('Nora',t,f,'KL',box,cols=2)
            save(cmp.resize((cmp.width*6,cmp.height*6),Image.Resampling.NEAREST),f'Nora/{t}/zoom/{f}')
