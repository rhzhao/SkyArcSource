from verify import *
from collections import Counter
rows=list(csv.reader(open('motion.csv')))[1:]
for st in pairs:
 a=sorted([z for z in rows if tuple(z[:2])==st],key=lambda z:-float(z[-1]))
 print(st,Counter(z[2] for z in a[:30]).most_common(3))
 for z in a[:5]: print(*z[2:])
