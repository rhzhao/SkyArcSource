"""Later runs i01-i04 (12 fixed samples, 4 repeats) against the frozen classes. Kept out of every frozen total."""
import csv,hashlib,scan
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
K={}
for r in csv.DictReader(open('classes.csv')):K[r['layer'],r['serial'],r['sha']]=r['class']
out=[]
for n in('i01','i02','i03','i04'):
    why,k=scan.judge(scan.M/n);print(n,'verdict',why or'F',len(k),'read frames')
    if why:continue
    J=[]
    for i,o,_ in k:
        for l in scan.SIZE:
            p=scan.M/n/(''if l=='final'else l)/f"{o['serial']}-{int(o['rep']):04}.bgra"
            if p.exists():J.append((n,l,o['serial'],o['rep'],i,o['uploads'],p))
    with ThreadPoolExecutor(8)as ex:H=list(ex.map(lambda j:hashlib.sha256(j[-1].read_bytes()).hexdigest(),J))
    out+=[(*j[:-1],h,K.get((j[1],j[2],h),'new'))for j,h in zip(J,H)]
with open('supplement.csv','w')as f:w=csv.writer(f);w.writerow('run layer serial rep step uploads sha frozen_class'.split());w.writerows(out)
print(Counter((r[1],r[-1])for r in out));print('not the common image',[(r[0],r[1],r[2],r[3],r[-1])for r in out if r[-1]!='0'])
