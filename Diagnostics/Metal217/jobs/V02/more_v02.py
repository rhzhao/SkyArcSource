from inspect_v02 import *
def more():
 seen={*range(1,15),20,21,22,23,24,27,28,34,35,38,41,48,52,55}
 with open("coverage.csv","x") as f:
  out=csv.writer(f);out.writerow(['id','folders','preview'])
  for i in range(1,57):
   if i not in seen:
    k=['hill64','hillon'][i%2]
    sheet(i,[(k,load('A-A-1-photo-'+k,i))],'hill',400)
   else:k='hilloff,hillon,hill64' if i in [6,7,8,10,13,20,21,22,24,27,28,34,38,41,52] else 'hilloff'
   out.writerow([f'{i:02}',k,f'{i:02}-hill.jpg'])
def hi(q):
 with open(f'high{q}.csv','x') as f:
  out=csv.writer(f);out.writerow('id key n gt8 gt32 peak x y ref test bbox alpha'.split())
  for i in ([6,10,20,21,22,24,27] if q=='on' else [6,24,27]):
   a=load('A-A-2-photo-hilloff',i);b=load('A-A-2-photo-hill'+q,i)
   compare(a,b,'q2hill'+q,i,out,True)
   sheet(i,[('q2 hilloff',a),('q2 hill'+q,b)],'q2hill'+q,390)
if __name__=='__main__':
 if sys.argv[1]=='more':more()
 else:hi(sys.argv[1])
