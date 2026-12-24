import csv,glob,os,itertools,statistics as S
N='/Volumes/SkyArcStorage/Deliveries/Sprint217/Nora'
W={'W2':(8.6,9.6),'W3':(13.12,14.12),'W4':(14.3,15.3),'W5':(16.3,17.3),'all':(0,99)}
R={}
for per in ('Dusk','Day'):
  for k in range(1,5):
    d=f'{N}/{per}/Flight{k}'
    fs=glob.glob(d+'/data/*.csv'); f=[x for x in fs if x.endswith('flight.csv')][0]
    rows=list(csv.DictReader(open(f)))
    src=open(d+'/run.json').read()
    m={}
    for w,(a,b) in W.items():
      r=[x for x in rows if a<=float(x['t'])<b]
      dd=[(float(r[i+1]['present_s'])-float(r[i]['present_s']))*1000 for i in range(len(r)-1)]
      m[w]=(S.mean(dd),len(dd),sorted({x['thermal'] for x in r}))
    R[(per,k)]=m
    print(per,k,{w:('%.2f'%v[0],v[1],''.join(v[2])) for w,v in m.items()})
def diff(w,front,back,runs=None):
  out={}
  for per in ('Day','Dusk'):
    out[per]=S.mean(R[(per,k)][w][0] for k in back)-S.mean(R[(per,k)][w][0] for k in front)
  return out, (out['Day']+out['Dusk'])/2
for w in W: print(w,'F34-F12',diff(w,[1,2],[3,4]),' F34-F2',diff(w,[2],[3,4]))
# leave-one-out W4
vals=[]
for per in ('Day','Dusk'):
  for k in range(1,5):
    o={}
    for p in ('Day','Dusk'):
      fr=[j for j in (1,2) if not (p==per and j==k)]; bk=[j for j in (3,4) if not (p==per and j==k)]
      o[p]=S.mean(R[(p,j)]['W4'][0] for j in bk)-S.mean(R[(p,j)]['W4'][0] for j in fr)
    vals.append(((per,k),round((o['Day']+o['Dusk'])/2,2)))
print('LOO W4',vals)
# permutation: all 4C2 x 4C2 splits per period of which runs labelled "late"
alls=[]
for cd in itertools.combinations(range(1,5),2):
  for cn in itertools.combinations(range(1,5),2):
    o=[]
    for p,c in (('Day',cd),('Dusk',cn)):
      bk=list(c); fr=[j for j in range(1,5) if j not in c]
      o.append(S.mean(R[(p,j)]['W4'][0] for j in bk)-S.mean(R[(p,j)]['W4'][0] for j in fr))
    alls.append(sum(o)/2)
obs=diff('W4',[1,2],[3,4])[1]
print('perm W4 n=%d obs=%.2f  >=obs: %d'%(len(alls),obs,sum(a>=obs-1e-9 for a in alls)), sorted(round(a,2) for a in alls)[-5:])
