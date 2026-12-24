from temporal import *
summary()
for k,g in pairs.items():
 rows=[z for z in csv.reader(open('steps.csv')) if tuple(z[:2])==k][1:]
 m=values([v[6] for v in rows])
 x=values([v['reflection_edge_x'] for v in T.values() if (v['scene'],v['time'])==k and v['reflection_edge_x']])
 print(k,'%.3f–%.3f'%(m.min(),m.max()),rows[m.argmax()][2],(np.diff(x).min(),np.diff(x).max()) if len(x) else '')
