import csv,glob
P='/Volumes/SkyArcStorage/Diagnostics/Sprint217/phone217/nora-217-20261219-'
def load(tag):
    r=glob.glob(P+tag+'*')[0]
    f=list(csv.DictReader(open(r+'/data/flight.csv')))
    out={};prev=None;amax=0
    for x in f:
        t=float(x['t']); g=float(x['gpu_end_s'])
        if t>=0:
            amax=max(amax,int(x['allocated_bytes']))
            if prev is not None and x['id']=='02' and prev[1]=='02':
                key=(x['x'],x['y'],x['z'])
                out.setdefault(key,[]).append((g-prev[0])*1e3)
        prev=(g,x['id']) if t>=0 else None
    return out,amax
a,am=load('133911');b,bm=load('134100')
k=[q for q in a if q in b and len(a[q])==1 and len(b[q])==1]
print('peak',am,bm,'pairs',len(k),'mean %.2f %.2f'%(sum(a[q][0] for q in k)/len(k),sum(b[q][0] for q in k)/len(k)),'a>b',sum(a[q][0]>b[q][0] for q in k))
