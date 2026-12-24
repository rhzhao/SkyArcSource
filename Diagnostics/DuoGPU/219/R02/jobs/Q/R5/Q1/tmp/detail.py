from inspect05 import *
def samples(s,d,keys,i):return [paths(f'Scene{s}/{d}/{l}')[i-1] for l in keys]
for i,letters in enumerate(['KLO','KLN','LNO','KLO','KLN','KLN'],1):
 board('Day-DYN-%02d'%i,samples(1,'Day',letters,i),1,947,(810,520,2090,1630))
for i,letters in enumerate(['KMQ','KMQ','KQR','KMQ','KQR','KQR'],1):
 board('Dusk-DYN-%02d'%i,samples(1,'Dusk',letters,i),1,947,(810,520,2090,1630))
