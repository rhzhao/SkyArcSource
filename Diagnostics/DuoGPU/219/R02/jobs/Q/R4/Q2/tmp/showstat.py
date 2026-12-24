from scan import *
a=np.genfromtxt('roi.csv',delimiter=',',names=True,dtype=None,encoding='utf8')
def pick(k,roi,l):return a[(a['clip']==k)&(a['roi']==roi)&(a['l']==l)]
for k in groups:
 for roi in dict.fromkeys(a['roi'][a['clip']==k]):
  x,y=[pick(k,roi,l) for l in 'KL']
  i=np.abs(x['mean']-y['mean']).argmax()
  print(k,roi,'maxMeanDiff',x['n'][i], x['mean'][i],y['mean'][i], 'mean gradient K,L',np.round([x['grad'].mean(),y['grad'].mean()],2),'peak',np.max(x['peak']),np.max(y['peak']))
  if roi in ('water','wave','reflect','twin'):
   for l,z in zip('KL',[x,y]):
    i=z['peak'].argmax()
    print(l,'peak',z[i],'range',min(z['peak']),max(z['peak']),'hi',min(z['hi']),max(z['hi']),'avg',round(z['mean'].mean(),3),'grad',min(z['grad']),max(z['grad']))
  if roi in ('facade','step','tower','center') and k in ('Dome-Dusk','Lake-Dusk','Port-Dusk','Roof-Dusk','East-Day'):
   print([(int(t['n']),round(float(t['mean']),1),round(float(u['mean']),1)) for t,u in zip(x,y) if abs(t['n']-x['n'][i])<=2])
