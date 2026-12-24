from audit import *
assert hashlib.sha256(index.read_bytes()).hexdigest()=='c894ad5a44080a3ed61b33f5261e6dfa18ea0215c5006526ba421249a5476344'
for r in rows:
 l,f,h=r.values()
 assert hashlib.sha256(files[l,f].read_bytes()).hexdigest()==h
for t,clusters in [('Day',[('KMP','MQR'),('R','L'),('L','O'),('OQ','KN'),('N','P')]),('Dusk',[('MOP','LQR'),('L','M'),('Q','K'),('KN','NP'),('R','O')])]:
 for c1,c2 in clusters:
  for k in range(1,7):
   f=f'DYN-{k:02}.png'
   a=files[f'Scene1/{t}/{c1[0]}',f].read_bytes()
   for n,C in enumerate([c1,c2],start=1):
    for s in C:
     assert a==files[f'Scene{n}/{t}/{s}',f].read_bytes()
 print(t,'verified')
