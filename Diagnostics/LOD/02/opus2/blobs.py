import csv,sys,collections
W=1536
def blobs(path):
    r=list(csv.DictReader(open(path))); at={int(q['y'])*W+int(q['x']):q for q in r}; seen=set(); out=[]
    for k in at:
        if k in seen: continue
        st=[k]; seen.add(k); b=[]
        while st:
            i=st.pop(); b.append(at[i])
            for dy in(-1,0,1):
                for dx in(-1,0,1):
                    j=i+dy*W+dx
                    if j in at and j not in seen: seen.add(j); st.append(j)
        out.append(b)
    return r,sorted(out,key=len,reverse=True)
if __name__=='__main__':
    for p in sys.argv[1:]:
        r,b=blobs(p); n=len(r)
        if not n: print(p,0); continue
        cls=collections.Counter()
        for q in r:
            d=float(q['depth'])
            c='removed part, host shaded by it' if q['same_part']=='0' else ('own part, depth<=0.02' if d<=0.02 else 'own part, retreated')
            cls[c]+=1
        big=[len(x) for x in b]
        print(f"{p.split('/')[-1]:22} px {n:5} blobs>=9px {sum(x>=9 for x in big):3} >=25 {sum(x>=25 for x in big):3} largest {big[:6]}  "+'; '.join(f'{k}: {v}' for k,v in cls.most_common())+f"; blocker same part {sum(q['own_blocks']=='1' for q in r)}, back-wound {sum(q['back']=='1' for q in r)}, stored n {sum(q['stored']=='1' for q in r)}, base page {sum(q['page']=='0' for q in r)}")
