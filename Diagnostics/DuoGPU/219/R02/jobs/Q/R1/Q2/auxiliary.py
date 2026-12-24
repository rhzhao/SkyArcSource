from inspect_frames import *
with open('aux-hash.csv','w') as out:
    cw=csv.writer(out)
    cw.writerow('set time file group sha256 width height'.split())
    for (s,t,f),hs in groups.items():
        if s not in ('Dome','East'):continue
        for g,h in hs.items():
            b=(root/s/t/g/f).read_bytes()
            assert sha(b)==h
            im=Image.open(io.BytesIO(b))
            cw.writerow([s,t,f,g,h,*im.size])
        if s=='East': assert hs['K']==hs['L']
        if int(f[-8:-4]) in (251,265,280,489,503,518):
            save(thumb(s,t,'K',f,650),f'{s}/{t}/{f}')
