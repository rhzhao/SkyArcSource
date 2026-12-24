"""Offline per-coordinate comparisons of rejected variants against identical same-scene F."""
from collect import *
from PIL import Image
import numpy as np
def pic(k,a,j):
    f=P/'runs'/f'r{k}-day-{a}'/'data'/f'Nora-{j:02}.png'
    with Image.open(f) as im:
        require(im.size==(2853,2007),'size')
        return np.asarray(im.convert('RGBA'),np.uint8),sha(f)
def calc(ka,a,kb,b):
    records=[]
    for i in range(1,6):
        f,h=pic(ka,'F',i)
        g,l=pic(kb,'F',i)
        require(h==l,'different F files')
        aa,ah=pic(ka,a,i)
        bb,bh=pic(kb,b,i)
        ma=(f!=aa).any(axis=2)
        mb=(g!=bb).any(axis=2)
        d=(aa!=bb).any(axis=2)
        common=ma&mb
        records.append(dict(number_left=f'{10*(ka-4)+i:02}',number_right=f'{10*(kb-4)+i:02}',left=a,right=b,reference=h,sha_left=ah,sha_right=bh,pixels_left=int(ma.sum()),pixels_right=int(mb.sum()),shared=int(common.sum()),identical_changed=int((common&~d).sum()),different_lr=int(d.sum())))
    file=P/f'R{kb}'/f'overlap-{a}-{b}.csv'
    if not file.exists():output(file,records)
    print(a,b,*[list(r.values())[-5:]for r in records])
if __name__=='__main__':
    _,ka,a,kb,b=sys.argv
    calc(int(ka),a,int(kb),b)
