from probe import *
def grad_edge(a,x,y,w,h,threshold):
 g=col(a,x-w,y,x+w+2,y+h)
 q=np.convolve(g,np.ones(9)/9,'valid')
 k=np.flatnonzero(q>threshold)
 return x-w+5+k[-1] if len(k) else -1
def high(a,x,y,w,h):
 u=red(a[y:y+h,x:x+w]); dy,dx=np.unravel_index(u.argmax(),u.shape)
 return x+dx,y+dy,u[dy,dx]
with open('tracks.csv','w') as o:
 print('scene,time,frame,main_x,main_y,main_red,reflection_edge_x,water_band_start_y,upper_red_x,upper_red_y,upper_red,upper_to_lower_y',file=o)
 for (s,t),g in pairs.items():
  for i,(f,z) in enumerate(g.items()):
   if s=='Roof' and not 537<=f<=544:continue
   if s=='East' and f>508:continue
   a=img(s,t,f)
   main=['']*3; edge=wy=''; upper=['']*4
   if s=='Roof':
    y=[1220,1282,1349,1424,1511,1616,1738,1887][f-537]
    main=high(a,1380,y+18,40,40)
    upper=[*high(a,1380,y-10,40,21)]
    upper.append(main[1]-upper[1])
   if s=='Lake':
    x=2320+round(9.5*i+.1*i*i)
    edge=grad_edge(a,x,1320,88,96,3.5 if t=='Day' else 7)
    main=high(a,x-36,408,72,56)
   if s=='Port':
    x=1952-2*i
    edge=grad_edge(a,x,648+2*i,48,52,3 if t=='Day' else 4)
    main=high(a,x-15,416+i,45,38)
   if s=='East':
    v=a[1400:,2060:2100].mean(1)
    b=v[:,2]-v[:,1]
    wy=1400+np.where(b<=4)[0][-1]+1 if np.all(b[-24:]>4) else ''
   print(s,t,f,*main,edge,wy,*upper,sep=',',file=o)
