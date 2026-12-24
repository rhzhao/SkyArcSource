from inspect_frames import *
from collections import defaultdict,Counter
def load():
    pts=defaultdict(dict)
    for row in csv.DictReader(open('main-points.csv')):
        v={}
        for q in row['rgbaByGroup'].split():
            k,z=q.split('=')
            for g in k:v[g]=tuple(map(int,z.split(',')))[:3]
        pts[row['time'],row['file']][int(row['x']),int(row['y'])]=(int(row['max']),v)
    return pts
def cross():
    for (s,t,f),h in groups.items():
        if s not in ('Dome','East'): continue
        for (a,b,c),d in groups.items():
            if a=='Nora' and b==t and set(d.values())&set(h.values()):
                print(s,t,f,c,''.join(g for g,v in d.items() if v in h.values()))
if __name__=='__main__':
    cross()
    pts=load()
    with open('regions.csv','w') as out:
        cw=csv.writer(out)
        cw.writerow('time file union gt1 gt4 gt16 gt32 peak x y peakRGB coLocatedDayDusk coLocatedGt16 KL_changed changesOutsideKL'.split())
        for (t,f),d in pts.items():
            other=pts['Day' if t=='Dusk' else 'Dusk',f]
            xy=max(d,key=lambda p:d[p][0]);x,y=xy
            mm,v=d[xy]
            overlap=d.keys()&other.keys()
            kl=sum(v['K']!=v['L'] for m,v in d.values())
            row=[t,f,len(d),*[sum(m>k for m,v in d.values()) for k in [1,4,16,32]],mm,x,y,' '.join(g+'='+','.join(map(str,z)) for g,z in v.items()),len(overlap),sum(d[p][0]>16 and other[p][0]>16 for p in overlap),kl,len(d)-kl]
            print(*row)
            cw.writerow(row)
            print('top tiles',Counter((x//100*100,y//100*100) for x,y in d).most_common(6))
            print('peak second',sorted([(m,p) for p,(m,v) in d.items() if v['K']==v['L']],reverse=True)[:2])
            bx=max(0,x-154); by=max(0,y-110)
            save(compare('Nora',t,f,list(groups['Nora',t,f]),(bx,by,bx+308,by+220)),f'Nora/{t}/spot/{f}')
