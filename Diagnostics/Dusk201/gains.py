import csv,sys,statistics as s
r=list(csv.DictReader(open(sys.argv[1])))
for pair,i in sorted(set((l['pair'], l['id']) for l in r)):
 vals=[]
 for k in range(4):
  a,b=[[float(l['gpu_ms']) for l in r if (l['pair'],l['id'],l['rep'],l['variant'])==(pair,i,str(k),v)] for v in pair]
  if a and b:vals.append(round(s.median(a)-s.median(b),3))
 print(pair,i,vals,round(s.median(vals),3))
